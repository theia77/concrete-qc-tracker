import pytest

import config
from src import rules


@pytest.mark.parametrize("volume, expected", [
    (1, 1), (5, 1), (5.5, 2), (6, 2), (15, 2), (16, 3), (30, 3), (31, 4), (50, 4),
    (50.5, 5), (51, 5), (100, 5), (101, 6), (600, 15),
])
def test_required_samples(volume, expected):
    assert rules.required_samples(volume) == expected


def test_required_samples_rejects_no_volume():
    with pytest.raises(ValueError):
        rules.required_samples(0)


@pytest.mark.parametrize("cubes, status", [
    ([85.0, 100.0, 115.0], "VALID"),       # exactly 15%
    ([28.305, 33.3, 38.295], "VALID"),     # exactly 15%, inexact in floating point
    ([84.9, 100.0, 115.1], "INVALID"),     # 15.1%
    ([40.0, 40.0, 30.0], "INVALID"),
    ([40.0, 40.0], "INCOMPLETE"),
    ([40.0, 40.0, 40.0, 40.0], "INCOMPLETE"),
])
def test_validity(cubes, status):
    assert rules.sample_result(cubes)["status"] == status


def test_sample_result_is_the_average():
    r = rules.sample_result([30.0, 33.0, 36.0])
    assert r["mean_mpa"] == pytest.approx(33.0)
    assert r["max_dev_pct"] == pytest.approx(100 * 3 / 33)


@pytest.mark.parametrize("fck, sd, expected", [
    (30, 5.0, 38.25),   # fck + 1.65s governs
    (30, 3.0, 36.5),    # low established s: fck + X governs
    (20, 4.0, 26.6),
])
def test_target_mean(fck, sd, expected):
    assert rules.target_mean(fck, sd) == pytest.approx(expected)


def test_assumed_sd_weak_control_switch(monkeypatch):
    assert rules.assumed_sd(30) == 5.0
    monkeypatch.setattr(config, "WEAK_SITE_CONTROL", True)
    assert rules.assumed_sd(30) == 6.0


@pytest.mark.parametrize("n, source", [(29, "assumed"), (30, "established")])
def test_sd_switch(n, source):
    results = [38.0 + (i % 2) for i in range(n)]
    sd, used = rules.sd_used(30, results)
    assert used == source
    assert sd == (5.0 if source == "assumed" else pytest.approx(0.5085, abs=1e-4))


@pytest.mark.parametrize("sd, required", [
    (5.0, 34.0),    # 4.125 rounds to 4.0
    (4.0, 33.5),    # 3.3 rounds to 3.5
    (4.5, 33.5),    # 3.7125 rounds to 3.5
    (5.5, 34.5),    # 4.5375 rounds to 4.5
    (3.0, 33.0),    # 2.5 is below the fck + 3 floor
])
def test_table11_required_mean(sd, required):
    assert rules.required_group_mean(30, sd) == required


def groups(results, sd=5.0):
    return rules.table11_groups(results, fck=30, sd=sd)


def test_table11_pass():
    g, = groups([36, 35, 34, 33])
    assert (g["status"], g["mean_ok"], g["individual_ok"]) == ("PASS", True, [True] * 4)


def test_table11_mean_exactly_at_limit_passes():
    g, = groups([34, 34, 34, 34])
    assert g["status"] == "PASS"


def test_table11_fails_mean_only():
    g, = groups([33, 33, 33, 33])
    assert (g["status"], g["mean_ok"], all(g["individual_ok"])) == ("FAIL", False, True)


def test_table11_fails_individual_only():
    g, = groups([40, 40, 40, 26])
    assert (g["status"], g["mean_ok"], g["individual_ok"][3]) == ("FAIL", True, False)


def test_table11_groups_do_not_overlap_and_trailing_is_pending():
    out = groups([36, 36, 36, 36, 36, 36, 36])
    assert [(g["group_no"], g["indices"], g["status"]) for g in out] == [
        (1, [0, 1, 2, 3], "PASS"), (2, [4, 5, 6], "PENDING")]


def test_table11_low_result_fails_even_before_its_group_is_full():
    g, = groups([36, 26.9, 36])
    assert g["status"] == "PENDING"
    assert g["individual_ok"] == [True, False, True]


def test_7day_rule():
    limit = 35 * config.R7_P10
    assert rules.early_warning(limit - 0.01, fck=35) is True
    assert rules.early_warning(limit, fck=35) is False
    assert rules.expected_7day(35, 5.0) == pytest.approx((35 + 8.25) * config.R7_MEDIAN)


@pytest.mark.parametrize("slump, placed, status", [
    (100, True, "IN_RANGE"), (150, True, "IN_RANGE"),
    (155, True, "HOLD"), (95, True, "HOLD"), (200, False, "REJECT_TRUCK"),
])
def test_slump(slump, placed, status):
    assert rules.slump_status(slump, 100, 150, placed) == status


@pytest.mark.parametrize("reasons, sample_verdicts, status", [
    ({"EARLY_WARNING_7D", "INDIVIDUAL_FAIL"}, ["FAIL"], "INVESTIGATE"),
    ({"UNDER_SAMPLED", "GROUP_MEAN_FAIL"}, ["FAIL", "PENDING"], "INVESTIGATE"),
    ({"EARLY_WARNING_7D"}, ["PENDING"], "HOLD"),
    ({"SLUMP_PLACED"}, ["PASS", "PASS"], "HOLD"),
    ({"EARLY_WARNING_7D"}, ["PASS", "PASS"], "ACCEPT"),     # released by 28-day pass
    ({"EARLY_WARNING_7D"}, ["PASS", "PENDING"], "HOLD"),
    ({"EARLY_WARNING_7D", "UNDER_SAMPLED"}, ["PASS"], "HOLD"),
    ({"INVALID_SAMPLE"}, [], "HOLD"),
    (set(), ["PASS", "PASS"], "ACCEPT"),
    (set(), ["PASS", "PENDING"], "PENDING_28D"),
    (set(), [], "PENDING_28D"),
])
def test_status_priority(reasons, sample_verdicts, status):
    assert rules.pour_status(reasons, sample_verdicts) == status


def test_status_rejects_unknown_reason():
    with pytest.raises(ValueError):
        rules.pour_status({"TYPO"}, ["PASS"])


def test_recommended_actions():
    investigate = rules.recommended_action("INVESTIGATE")
    for text in ("PMC", "IS 516", "at least 3 cores", "85%", "75%"):
        assert text in investigate
    assert "56-day" in rules.recommended_action("HOLD")
    assert rules.recommended_action("ACCEPT") == ""


def truck(truck_id, pour, minute, grade="M30", volume=7.0, placed=True):
    return {"truck_id": truck_id, "pour_id": pour, "grade": grade,
            "arrival_time": f"2025-03-03T09:{minute:02d}", "volume_m3": volume, "placed": placed}


def test_affected_quantity_spans_first_to_last_sample():
    deliveries = [
        truck("T0", "P0", 0), truck("T1", "P1", 1), truck("T2", "P2", 2),
        truck("X", "P9", 3, grade="M40"), truck("R", "P2", 4, placed=False),
        truck("T3", "P3", 5), truck("T4", "P4", 6),
    ]
    out = rules.affected_concrete(deliveries, sampled_truck_ids=["T3", "T1"])
    assert out == {"truck_ids": ["T1", "T2", "T3"], "pour_ids": ["P1", "P2", "P3"], "volume_m3": 21.0}


def test_affected_quantity_of_one_failed_result_is_its_batch():
    out = rules.affected_concrete([truck("T1", "P1", 1), truck("T2", "P1", 2)], ["T2"])
    assert out["truck_ids"] == ["T2"] and out["volume_m3"] == 7.0


def test_warning_scorecard():
    pairs = [(True, True), (True, False), (False, True), (False, False), (False, False), (True, None)]
    assert rules.warning_scorecard(pairs) == {
        "caught": 1, "false_alarm": 1, "missed": 1, "quiet_and_passed": 2, "awaiting_28d": 1}


def test_scatter_separates_cubes_from_batches():
    steady_cubes = rules.scatter([[30, 30, 30], [40, 40, 40]])
    assert steady_cubes["within_sample_sd_mpa"] == 0
    assert steady_cubes["between_sample_sd_mpa"] == pytest.approx(7.0711, abs=1e-4)
    noisy_cubes = rules.scatter([[32, 35, 38], [32, 35, 38]])
    assert noisy_cubes["within_sample_sd_mpa"] == pytest.approx(3.0)
    assert noisy_cubes["between_sample_sd_mpa"] == 0
