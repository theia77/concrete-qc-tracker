import pandas as pd
import pytest

from src import build_db, cusum, simulate_site, validate


@pytest.fixture(scope="module")
def data():
    return simulate_site.generate()


@pytest.fixture(scope="module")
def twin():
    return simulate_site.generate(shifts=False)


@pytest.fixture(scope="module")
def con(data, tmp_path_factory):
    con = build_db.build(tmp_path_factory.mktemp("val") / "site.db")
    simulate_site.load(con, data)
    cusum.write(con)
    yield con
    con.close()


@pytest.fixture(scope="module")
def checked(data, con):
    return validate.check(data, con)


def test_planted_issues(checked):
    """Every planted problem gets its expected flag (CLAUDE.md s.9)."""
    issues = checked["issues"]
    assert len(issues) == 6
    assert issues["caught"].all(), issues[~issues["caught"]].to_string()


def test_views_raise_nothing_the_rules_do_not_justify(checked):
    assert checked["false_positives"] == set()
    assert checked["missed_by_views"] == set()


def test_every_flag_gets_exactly_one_cause(data, con, checked):
    flags = checked["flags"]
    assert set(zip(flags["pour_id"], flags["reason"])) == validate.view_flags(con)
    assert not flags.duplicated(["pour_id", "reason"]).any()
    assert set(flags["cause"]) <= {"PLANTED", "DRIFT", "KNOCK_ON", "CHANCE"}


def test_a_flag_absent_from_the_clean_twin_is_never_called_chance(checked, twin):
    twin_flags = validate.rule_flags(twin)
    for row in checked["flags"].itertuples():
        if row.cause == "CHANCE":
            assert (row.pour_id, row.reason) in twin_flags
        if row.cause in ("DRIFT", "KNOCK_ON"):
            assert (row.pour_id, row.reason) not in twin_flags


def test_clean_twin_uses_the_same_draws(data, twin):
    for table in ("pours", "samples"):
        pd.testing.assert_frame_equal(data[table], twin[table])
    both = data["cubes"].merge(twin["cubes"], on="cube_id", suffixes=("", "_twin"))
    assert len(both) == len(data["cubes"]) == len(twin["cubes"])
    changed = set(both[both["strength_mpa"] != both["strength_mpa_twin"]]["sample_id"])
    key = data["planted"].set_index("type")
    drift_pours = key.loc["SUPPLIER_DRIFT", "pour_id"].split(";")
    planted = set(data["samples"][data["samples"]["pour_id"].isin(drift_pours)]["sample_id"])
    planted |= {key.loc["BAD_BATCH", "sample_id"]} | set(key.loc["LOW_GROUP_MEAN", "sample_id"].split(";"))
    assert changed and changed <= planted


def test_a_flag_the_rules_cannot_reproduce_is_a_false_positive(data, con):
    clean_pour = con.execute("SELECT pour_id FROM v_pour_status WHERE reason_codes IS NULL").fetchone()
    pour_id = clean_pour[0] if clean_pour else "P0001"
    fake = validate.view_flags(con) | {(pour_id, "UNDER_SAMPLED")}
    assert fake - validate.rule_flags(data) == {(pour_id, "UNDER_SAMPLED")}


def test_python_cusum_matches_the_table(data, con):
    table = pd.read_sql("SELECT supplier_id, basis, seq, sample_id, cusum, is_signal FROM supplier_cusum "
                        "ORDER BY basis, supplier_id, seq", con)
    ours = validate.cusum_frame(validate.sample_table(data))
    ours = ours.sort_values(["basis", "supplier_id", "seq"]).reset_index(drop=True)
    assert list(ours["sample_id"]) == list(table["sample_id"])
    assert list(ours["cusum"]) == pytest.approx(list(table["cusum"]))


def test_report_is_reproducible_and_says_simulated(data, con, tmp_path):
    first, second = tmp_path / "a.md", tmp_path / "b.md"
    validate.write_report(data, con, first)
    validate.write_report(data, con, second)
    text = first.read_text(encoding="utf-8")
    assert text == second.read_text(encoding="utf-8")
    assert "SIMULATED" in text and "False positives" in text
