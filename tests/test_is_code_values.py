"""Code values typed in by hand from the IS texts, not read from config.py.

The simulator and the checks share config.py, so a wrong value there would pass every
other test. Sources and how they were read: docs/IS_CODES.md.
"""
import pytest

import config
from src import rules


def test_assumed_sd_is_456_table_8_amendment_4():
    assert config.ASSUMED_SD_MPA == {10: 3.5, 15: 3.5, 20: 4.0, 25: 4.0,
                                     30: 5.0, 35: 5.0, 40: 5.0, 45: 5.0, 50: 5.0}
    assert config.WEAK_SITE_CONTROL_ADD_MPA == 1.0


@pytest.mark.parametrize("fck, target", [(10, 15.775), (15, 20.775), (20, 26.6), (25, 31.6), (30, 38.25),
                                         (35, 43.25), (40, 48.25), (45, 53.25), (50, 58.25)])
def test_target_mean_is_10262_clause_4_2(fck, target):
    assert rules.target_mean(fck, rules.assumed_sd(fck)) == pytest.approx(target)


@pytest.mark.parametrize("fck, x", [(10, 5.0), (15, 5.0), (20, 5.5), (25, 5.5), (30, 6.5), (40, 6.5), (50, 6.5)])
def test_x_governs_when_s_is_low_is_10262_table_1(fck, x):
    assert rules.target_mean(fck, 1.0) == pytest.approx(fck + x)


@pytest.mark.parametrize("volume, samples", [(1, 1), (5, 1), (6, 2), (15, 2), (16, 3), (30, 3), (31, 4), (50, 4),
                                             (51, 5), (100, 5), (101, 6), (150, 6), (151, 7)])
def test_sampling_is_456_clause_15_2_2(volume, samples):
    assert rules.required_samples(volume) == samples


@pytest.mark.parametrize("fck, sd, required", [
    (30, 5.0, 34.0),   # 0.825 x 5.0 = 4.125 -> 4.0
    (30, 3.0, 33.0),   # 2.475 -> 2.5, so fck + 3 governs
    (35, 5.748, 39.5),  # 4.742 -> 4.5
    (40, 6.0, 45.0),   # 4.95 -> 5.0
])
def test_group_mean_is_456_table_11_amendment_4(fck, sd, required):
    assert rules.required_group_mean(fck, sd) == pytest.approx(required)


def test_individual_limit_is_456_table_11_amendment_4():
    ok = rules.table11_groups([27.0, 40, 40, 40], 30, 5.0)[0]
    low = rules.table11_groups([26.9, 40, 40, 40], 30, 5.0)[0]
    assert ok["status"] == "PASS" and low["status"] == "FAIL"


def test_other_is_456_limits():
    assert config.MIN_RESULTS_FOR_ESTABLISHED_SD == 30                              # Cl. 9.2.4.1
    assert (config.EARLY_AGE_DAYS, config.ACCEPT_AGE_DAYS) == (7, 28)               # Cl. 15.1.1
    assert (config.CUBES_PER_SAMPLE, config.MAX_CUBE_DEVIATION_PCT) == (3, 15.0)    # Cl. 15.3, 15.4
    assert (config.CORE_MIN_COUNT, config.CORE_MEAN_MIN_FRACTION,
            config.CORE_SINGLE_MIN_FRACTION) == (3, 0.85, 0.75)                     # Cl. 17.4
    assert config.MAX_WC_RATIO == {"mild": 0.55, "moderate": 0.50, "severe": 0.45,  # Table 5
                                   "very_severe": 0.45, "extreme": 0.40}


def test_slump_range_is_the_is_4926_tolerance():
    specified = (config.SLUMP_MIN_MM + config.SLUMP_MAX_MM) / 2
    assert config.SLUMP_MAX_MM - specified == min(25, specified / 3)                # Cl. 6.2.1


def test_cores_are_not_optional_after_a_cube_failure():
    """IS 456 Cl. 17.3 as substituted by Amendment 6 (June 2024): cores "shall" be tested."""
    text = rules.recommended_action("INVESTIGATE")
    assert "If still doubtful" not in text
    assert text.index("cores") < text.index("UPV")


@pytest.mark.parametrize("fck", [30, 35, 40])
def test_rounding_results_to_half_mpa_changes_no_verdict(fck):
    """IS 516 (Part 1/Sec 1):2021 reports strength to the nearest 0.5 MPa; the tracker keeps more digits."""
    import sqlite3
    with sqlite3.connect(config.DB_PATH) as con:
        means = [r[0] for r in con.execute(
            "SELECT mean_mpa FROM v_table11_members WHERE fck_mpa = ? ORDER BY rn", (fck,))]

    def verdicts(values):
        out = []
        for i in range(4, len(values) + 1, 4):
            sd, _ = rules.sd_used(fck, values[:i])
            group = rules.table11_groups(values[i - 4:i], fck, sd)[0]
            out.append((group["mean_ok"], group["individual_ok"]))
        return out
    assert means and verdicts(means) == verdicts([int(2 * m + 0.5) / 2 for m in means])
