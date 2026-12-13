from datetime import date, timedelta

import pandas as pd
import pytest

import config
from src import build_db, rules, simulate_site as sim


@pytest.fixture(scope="module")
def site():
    return sim.generate()


@pytest.fixture(scope="module")
def joined(site):
    """One row per sample and age, with pour and truck details."""
    cubes = site["cubes"].groupby(["sample_id", "age_days"])["strength_mpa"].apply(list).reset_index()
    out = (cubes.merge(site["samples"], on="sample_id")
           .merge(site["pours"], on="pour_id")
           .merge(site["mixes"][["mix_id", "fck_mpa"]], on="mix_id")
           .merge(site["deliveries"][["truck_id", "arrival_time", "slump_mm"]], on="truck_id"))
    out["result"] = [rules.sample_result(c) for c in out["strength_mpa"]]
    out["mean_mpa"] = [r["mean_mpa"] for r in out["result"]]
    out["status"] = [r["status"] for r in out["result"]]
    return out


def issue(site, kind):
    rows = site["planted"][site["planted"]["type"] == kind]
    assert len(rows) == 1, kind
    return rows.iloc[0]


def test_same_seed_gives_identical_data(site):
    again = sim.generate()
    assert site.keys() == again.keys()
    for name in site:
        pd.testing.assert_frame_equal(site[name], again[name])


def test_loads_into_the_database_and_rebuilds_identically(tmp_path):
    def dump():
        con = build_db.build(tmp_path / "s.db")
        sim.load(con, sim.generate())
        rows = list(con.iterdump())
        con.close()
        return rows
    assert dump() == dump()


def test_all_pours_are_marked_simulated_and_avoid_sundays(site):
    pours = site["pours"]
    assert set(pours["is_simulated"]) == {1}
    assert not any(date.fromisoformat(d).weekday() == 6 for d in pours["cast_date"])
    assert min(pours["cast_date"]) == config.START_DATE.isoformat()
    assert set(pours["floor"]) == set(range(config.RAFT_FLOOR, config.TOP_FLOOR + 1))


def test_grades_follow_element_and_floor(site):
    def expected(row):
        if row.element in ("raft", "basement_wall", "slab_beam"):
            return f"M{config.ELEMENT_GRADES[row.element]}"
        return "M40" if row.floor <= 7 else "M35" if row.floor <= 15 else "M30"
    assert all(row.mix_id == expected(row) for row in site["pours"].itertuples())


def test_dates_and_as_of(site, joined):
    last = date.fromisoformat(max(site["pours"]["cast_date"]))
    as_of = (last + timedelta(days=config.AS_OF_DAYS_AFTER_LAST_POUR)).isoformat()
    cubes = site["cubes"].merge(site["samples"]).merge(site["pours"])
    expected = [(date.fromisoformat(c) + timedelta(days=int(a))).isoformat()
                for c, a in zip(cubes["cast_date"], cubes["age_days"])]
    assert list(cubes["test_date"]) == expected
    assert cubes["test_date"].max() <= as_of
    without_28 = set(site["samples"]["sample_id"]) - set(joined[joined["age_days"] == 28]["sample_id"])
    assert without_28, "some results must still be pending"


def test_pour_volume_is_the_placed_truck_volume(site):
    d = site["deliveries"]
    placed = d[d["placed"] == 1].groupby("pour_id")["volume_m3"].sum()
    for row in site["pours"].itertuples():
        assert placed[row.pour_id] == pytest.approx(row.volume_m3)
    assert d["volume_m3"].max() <= config.TRUCK_VOLUME_M3


def test_only_the_under_sampled_pour_is_short(site):
    taken = site["samples"].groupby("pour_id").size()
    short = [p.pour_id for p in site["pours"].itertuples()
             if taken[p.pour_id] < rules.required_samples(p.volume_m3)]
    planted = issue(site, "UNDER_SAMPLED")
    assert short == [planted["pour_id"]]
    assert taken[short[0]] == 4
    assert site["pours"].set_index("pour_id").loc[short[0], "volume_m3"] == 55


def test_only_the_planted_truck_is_placed_out_of_slump(site):
    d = site["deliveries"]
    outside = ~d["slump_mm"].between(config.SLUMP_MIN_MM, config.SLUMP_MAX_MM)
    bad = d[outside & (d["placed"] == 1)]
    assert list(bad["truck_id"]) == [issue(site, "SLUMP_OUT_OF_RANGE")["truck_id"]]
    assert list(bad["slump_mm"]) == [config.BAD_SLUMP_MM]
    assert (d[d["placed"] == 0]["slump_mm"].between(config.SLUMP_MIN_MM, config.SLUMP_MAX_MM)).sum() == 0


def test_only_the_planted_sample_is_invalid(site, joined):
    assert set(joined[joined["status"] != "VALID"]["sample_id"]) == {issue(site, "INVALID_SAMPLE")["sample_id"]}


def test_bad_batch_fails_and_raises_the_7_day_warning(site, joined):
    planted = issue(site, "BAD_BATCH")
    rows = joined[joined["sample_id"] == planted["sample_id"]].set_index("age_days")
    fck = rows.loc[28, "fck_mpa"]
    assert (fck, rows.loc[28, "element"]) == (35, "column_wall")
    assert rows.loc[28, "mean_mpa"] < fck - config.TABLE11_INDIVIDUAL_MARGIN_MPA
    assert rules.early_warning(rows.loc[7, "mean_mpa"], fck)


def test_low_group_is_one_table11_group_failing_on_mean_only(site, joined):
    valid = joined[(joined["age_days"] == 28) & (joined["mix_id"] == "M30") & (joined["status"] == "VALID")]
    valid = valid.sort_values(["cast_date", "arrival_time", "sample_id"])
    ids = list(valid["sample_id"])
    planted = issue(site, "LOW_GROUP_MEAN")["sample_id"].split(";")
    start = ids.index(planted[0])
    assert start % config.TABLE11_GROUP_SIZE == 0 and ids[start:start + 4] == planted
    results = list(valid["mean_mpa"].iloc[start:start + 4])
    assert config.DRIFT_SUPPLIER not in set(valid["supplier_id"].iloc[start:start + 4])
    assert min(results) >= 30 - config.TABLE11_INDIVIDUAL_MARGIN_MPA
    assert sum(results) / 4 < 30 + config.TABLE11_MEAN_MARGIN_MPA


def test_answer_key_has_every_planted_type(site):
    assert sorted(site["planted"]["type"]) == sorted([
        "SUPPLIER_DRIFT", "BAD_BATCH", "SLUMP_OUT_OF_RANGE", "INVALID_SAMPLE",
        "UNDER_SAMPLED", "LOW_GROUP_MEAN"])


def test_supplier_shares_are_near_the_plan(site):
    share = site["pours"]["supplier_id"].value_counts(normalize=True)
    for name, spec in config.SUPPLIERS.items():
        assert share[name] == pytest.approx(spec["share"], abs=0.03)


def test_drifting_supplier_has_enough_results_to_be_detected(site, joined):
    start = site["pours"].query("floor >= @config.DRIFT_START_FLOOR")["cast_date"].min()
    after = joined[(joined["age_days"] == 28) & (joined["supplier_id"] == config.DRIFT_SUPPLIER)
                   & (joined["cast_date"] >= start)]
    assert len(after) >= 15
