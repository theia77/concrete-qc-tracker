import pandas as pd
import pytest

import config
from src import build_db, cusum, rules, simulate_site


def read(con, sql):
    return pd.read_sql(sql, con)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    con = build_db.build(tmp_path_factory.mktemp("v") / "site.db")
    simulate_site.load(con, simulate_site.generate())
    cusum.write(con)
    yield con
    con.close()


class Small:
    """A hand-made site: one M30 mix, one supplier, one sample per truck."""

    def __init__(self, path):
        self.con = build_db.build(path)
        self.con.execute("INSERT INTO suppliers VALUES ('A','Plant A','x',1)")
        self.con.execute("INSERT INTO mixes VALUES ('M30','M30',30,5,38.25,100,150,0.5)")
        self.trucks = 0

    def pour(self, pour_id, volume, samples=(), day=3):
        """samples: list of (7-day cubes or None, 28-day cubes or None)."""
        date = f"2025-03-{day:02d}"
        self.con.execute("INSERT INTO pours VALUES (?,?,1,'slab_beam','M30','A',?,1)", (pour_id, date, volume))
        for no, (early, final) in enumerate(samples, 1):
            self.trucks += 1
            truck, sample = f"T{self.trucks:03d}", f"S{self.trucks:03d}"
            clock = f"{date}T{6 + self.trucks // 60:02d}:{self.trucks % 60:02d}"
            self.con.execute("INSERT INTO deliveries VALUES (?,?,?,7,125,1)", (truck, pour_id, clock))
            self.con.execute("INSERT INTO samples VALUES (?,?,?,?)", (sample, pour_id, truck, no))
            for age, values, tested in ((7, early, "2025-03-28"), (28, final, "2025-04-28")):
                for k, v in enumerate(values or [], 1):
                    self.con.execute("INSERT INTO cubes VALUES (?,?,?,?,?,?)",
                                     (f"{sample}-{age}-{k}", sample, age, k, tested, v))
        return self

    def one(self, sql):
        return self.con.execute(sql).fetchone()


@pytest.fixture
def small(tmp_path):
    s = Small(tmp_path / "small.db")
    yield s
    s.con.close()


def flat(value):
    return [value] * 3


@pytest.mark.parametrize("volume, required", [
    (1, 1), (5, 1), (5.5, 2), (6, 2), (15, 2), (16, 3), (30, 3), (31, 4),
    (50, 4), (50.5, 5), (51, 5), (100, 5), (101, 6), (600, 15),
])
def test_sampling_view_boundaries(small, volume, required):
    small.pour("P1", volume)
    assert small.one("SELECT required_samples, actual_samples, is_short FROM v_sampling_check") == (required, 0, 1)


@pytest.mark.parametrize("cubes, status", [
    ([85.0, 100.0, 115.0], "VALID"), ([28.305, 33.3, 38.295], "VALID"),
    ([84.9, 100.0, 115.1], "INVALID"), ([40.0, 40.0], "INCOMPLETE"),
])
def test_validity_in_sql(small, cubes, status):
    small.pour("P1", 5, [(None, cubes)])
    assert small.one("SELECT status FROM v_sample_results")[0] == status


def test_invalid_sample_stays_out_of_table11(small):
    small.pour("P1", 30, [(None, flat(36)), (None, [40, 40, 20]), (None, flat(36))])
    assert small.one("SELECT n_results, status FROM v_table11_groups") == (2, "PENDING")
    assert small.one("SELECT status, reason_codes FROM v_pour_status") == (
        "HOLD", "GROUP_INCOMPLETE,INVALID_SAMPLE")


def test_failed_group_mean_marks_every_batch_from_first_to_last_sample(small):
    small.pour("P1", 15, [(None, flat(32)), (None, flat(32))])
    small.pour("P2", 5, [(None, flat(32))])
    small.pour("P3", 5, [(None, flat(32))])
    assert small.one("SELECT mean_ok, status FROM v_table11_groups") == (0, "FAIL")
    rows = small.con.execute("SELECT pour_id, status FROM v_pour_status ORDER BY 1").fetchall()
    assert rows == [("P1", "INVESTIGATE"), ("P2", "INVESTIGATE"), ("P3", "INVESTIGATE")]
    assert small.one("SELECT COUNT(DISTINCT truck_id), SUM(volume_m3) FROM v_affected_concrete") == (4, 28)


def test_one_low_result_puts_only_its_own_pour_at_risk(small):
    small.pour("P1", 5, [(None, flat(26))])
    for pour in ("P2", "P3", "P4"):
        small.pour(pour, 5, [(None, flat(45))])
    assert small.one("SELECT mean_ok, status FROM v_table11_groups") == (1, "FAIL")
    rows = small.con.execute("SELECT pour_id, status FROM v_pour_status ORDER BY 1").fetchall()
    assert rows == [("P1", "INVESTIGATE"), ("P2", "ACCEPT"), ("P3", "ACCEPT"), ("P4", "ACCEPT")]


def test_7day_hold_is_released_by_a_passing_group(small):
    small.pour("P1", 5, [(flat(10), flat(40))])
    assert small.one("SELECT status FROM v_pour_status")[0] == "HOLD"
    for pour in ("P2", "P3", "P4"):
        small.pour(pour, 5, [(flat(25), flat(40))])
    assert small.one("SELECT status FROM v_pour_status WHERE pour_id='P1'")[0] == "ACCEPT"


def test_sample_view_matches_python(site):
    view = read(site, "SELECT sample_id, age_days, mean_mpa, status FROM v_sample_results")
    cubes = read(site, "SELECT sample_id, age_days, strength_mpa FROM cubes")
    for (sample, age), g in cubes.groupby(["sample_id", "age_days"]):
        expected = rules.sample_result(list(g["strength_mpa"]))
        row = view[(view["sample_id"] == sample) & (view["age_days"] == age)].iloc[0]
        assert row["status"] == expected["status"]
        assert row["mean_mpa"] == pytest.approx(expected["mean_mpa"])


def test_table11_view_matches_python_with_running_sd(site):
    ordered = read(site, """SELECT grade, fck_mpa, mean_mpa FROM v_sample_results
        WHERE age_days = 28 AND status = 'VALID' ORDER BY grade, test_date, arrival_time, sample_id""")
    view = read(site, "SELECT * FROM v_table11_groups").set_index(["grade", "group_no"])
    count = 0
    for grade, g in ordered.groupby("grade"):
        results, fck = list(g["mean_mpa"]), int(g["fck_mpa"].iloc[0])
        for start in range(0, len(results), 4):
            chunk = results[start:start + 4]
            sd, source = rules.sd_used(fck, results[:start + len(chunk)])
            expected, = rules.table11_groups(chunk, fck, sd)
            row = view.loc[(grade, start // 4 + 1)]
            assert (row["sd_source"], row["status"]) == (source, expected["status"])
            assert row["sd_mpa"] == pytest.approx(sd)
            assert row["required_mean_mpa"] == expected["required_mean_mpa"]
            count += 1
    assert count == len(view)


def test_pour_status_view_matches_python(site):
    pours = read(site, "SELECT * FROM v_pour_status")
    assert len(pours) == len(read(site, "SELECT * FROM pours"))
    for row in pours.itertuples():
        verdicts = ["PASS"] * row.n_pass + ["FAIL"] * row.n_fail + ["PENDING"] * row.n_pending
        reasons = set() if pd.isna(row.reason_codes) else set(row.reason_codes.split(","))
        assert row.status == rules.pour_status(reasons, verdicts), row.pour_id
        assert ("" if pd.isna(row.recommended_action) else row.recommended_action) == \
            rules.recommended_action(row.status)


def test_slump_and_warning_views_match_python(site):
    for row in read(site, "SELECT * FROM v_slump_check").itertuples():
        assert row.slump_status == rules.slump_status(row.slump_mm, row.slump_min_mm,
                                                      row.slump_max_mm, row.placed)
    for row in read(site, "SELECT * FROM v_7day_warning").itertuples():
        assert bool(row.is_warning) == rules.early_warning(row.mean_7d_mpa, row.fck_mpa)


def test_scatter_and_scorecard_views(site):
    results = read(site, "SELECT * FROM v_sample_results WHERE age_days = 28 AND status = 'VALID'")
    cubes = read(site, "SELECT sample_id, strength_mpa FROM cubes WHERE age_days = 28")
    for row in read(site, "SELECT * FROM v_scatter").itertuples():
        ids = results[(results["supplier_id"] == row.supplier_id) & (results["grade"] == row.grade)]["sample_id"]
        if len(ids) < 2:
            continue
        expected = rules.scatter([list(cubes[cubes["sample_id"] == i]["strength_mpa"]) for i in ids])
        assert row.within_sample_sd_mpa == pytest.approx(expected["within_sample_sd_mpa"])
        assert row.between_sample_sd_mpa == pytest.approx(expected["between_sample_sd_mpa"])
    early = read(site, "SELECT COUNT(*) n FROM v_7day_warning").n[0]
    totals = read(site, "SELECT basis, SUM(samples) n FROM v_warning_scorecard GROUP BY basis")
    assert list(totals["n"]) == [early, early]


@pytest.mark.parametrize("z, expected", [
    ([1.0, 1.0], [0, 0]),
    ([-1.0, -1.0, 2.0], [-0.5, -1.0, 0]),
])
def test_cusum_arithmetic(z, expected):
    assert cusum.lower_cusum(z) == pytest.approx(expected)


def test_cusum_table_covers_every_valid_result(site):
    for basis, age in (("28D", 28), ("7D_PREDICTED", 7)):
        n = site.execute("SELECT COUNT(*) FROM v_sample_results WHERE age_days=? AND status='VALID'",
                         (age,)).fetchone()[0]
        got = site.execute("SELECT COUNT(*) FROM supplier_cusum WHERE basis=?", (basis,)).fetchone()[0]
        assert got == n > 0
    bad = site.execute("SELECT COUNT(*) FROM supplier_cusum WHERE is_signal <> (cusum < -4)").fetchone()[0]
    assert bad == 0


def test_early_watch_predicts_28_days_from_7(small):
    """OWN RULE: predicted 28-day = 7-day / R7_MEDIAN, then the same z and CUSUM."""
    small.pour("P1", 10, [(flat(20.0), flat(38.25)), (flat(20.0), None)])
    cusum.write(small.con)
    z = small.con.execute("SELECT z FROM supplier_cusum WHERE basis='7D_PREDICTED' ORDER BY seq").fetchall()
    assert [r[0] for r in z] == pytest.approx([(20.0 / config.R7_MEDIAN - 38.25) / 5] * 2)
    assert small.one("SELECT COUNT(*) FROM supplier_cusum WHERE basis='28D'")[0] == 1
