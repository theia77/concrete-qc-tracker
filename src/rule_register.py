"""Rows of the `rules` table. Numbers come from config.py; sources are stated here."""
import config

OWN = "OWN RULE"


def _code(rule_id, description, value, unit, clause, checked):
    return (rule_id, description, value, unit, clause, 1, checked, None)


def _own(rule_id, description, value, unit, rationale):
    return (rule_id, description, value, unit, OWN, 0, None, rationale)


def rows():
    add = config.WEAK_SITE_CONTROL_ADD_MPA if config.WEAK_SITE_CONTROL else 0.0
    out = []
    for grade in sorted(config.ASSUMED_SD_MPA):
        out.append(_code(f"SD_ASSUMED_M{grade}", f"Assumed standard deviation, M{grade}",
                         config.ASSUMED_SD_MPA[grade] + add, "MPa", "IS 456:2000 Table 8", "A"))
        out.append(_code(f"TARGET_X_M{grade}", f"X in target mean = max(fck + K*s, fck + X), M{grade}",
                         config.TARGET_MEAN_X_MPA[grade], "MPa", "IS 10262:2019 Cl. 4.2, Table 1", "A"))
    out += [
        _code("TARGET_MEAN_K", "K in target mean = max(fck + K*s, fck + X)",
              config.TARGET_MEAN_K, "-", "IS 10262:2019 Cl. 4.2", "A"),
        _code("SD_MIN_RESULTS", "Results needed before an established s replaces Table 8",
              config.MIN_RESULTS_FOR_ESTABLISHED_SD, "results", "IS 456:2000 Cl. 9.2.4.1", "A"),
        _code("ACCEPT_AGE", "Only the strength at this age decides acceptance",
              config.ACCEPT_AGE_DAYS, "days", "IS 456:2000 Cl. 15.1.1", "A"),
        _code("SAMPLING_EXTRA_STEP", "One extra sample per additional volume above the last band",
              config.SAMPLING_EXTRA_STEP_M3, "m3", "IS 456:2000 Cl. 15.2.2", "A"),
        _code("CUBES_PER_SAMPLE", "Specimens per sample at 28 days",
              config.CUBES_PER_SAMPLE, "cubes", "IS 456:2000 Cl. 15.3", "A"),
        _code("VALIDITY_MAX_DEV", "Sample invalid if a cube differs from the average by more than this",
              config.MAX_CUBE_DEVIATION_PCT, "%", "IS 456:2000 Cl. 15.4", "A"),
        _code("T11_GROUP_SIZE", "Consecutive non-overlapping results in a group",
              config.TABLE11_GROUP_SIZE, "results", "IS 456:2000 Cl. 16.1", "A"),
        _code("T11_SD_FACTOR", "Group mean >= fck + factor*s",
              config.TABLE11_SD_FACTOR, "-", "IS 456:2000 Table 11 (Amd. 4)", "A"),
        _code("T11_ROUND_TO", "factor*s is rounded to the nearest",
              config.TABLE11_ROUND_TO_MPA, "MPa", "IS 456:2000 Table 11 (Amd. 4)", "A"),
        _code("T11_MEAN_MARGIN", "Group mean is also at least fck + this",
              config.TABLE11_MEAN_MARGIN_MPA, "MPa", "IS 456:2000 Table 11 (Amd. 4)", "A"),
        _code("T11_INDIVIDUAL_MARGIN", "Each result >= fck - this",
              config.TABLE11_INDIVIDUAL_MARGIN_MPA, "MPa", "IS 456:2000 Table 11 (Amd. 4)", "A"),
        _code("AFFECTED_QUANTITY", "Failed group: all batches from first to last sample; "
              "failed result: its own batch", None, None, "IS 456:2000 Cl. 16.3", "A"),
        _code("CORE_MIN_COUNT", "Fewest cores to test",
              config.CORE_MIN_COUNT, "cores", "IS 456:2000 Cl. 17.4.1", "A"),
        _code("CORE_MEAN_MIN", "Average equivalent cube strength of the cores, as a share of the specified strength",
              config.CORE_MEAN_MIN_FRACTION, "fraction", "IS 456:2000 Cl. 17.4.3", "A"),
        _code("CORE_SINGLE_MIN", "No single core below this share of the specified strength",
              config.CORE_SINGLE_MIN_FRACTION, "fraction", "IS 456:2000 Cl. 17.4.3", "A"),
        _code("MAX_WC_RATIO", f"Max free water-cement ratio, reinforced, {config.EXPOSURE} exposure",
              config.MAX_WC_RATIO[config.EXPOSURE], "-", "IS 456:2000 Table 5", "A"),
        _own("R7_MEDIAN", "Typical 7/28-day strength ratio", config.R7_MEDIAN, "-",
             f"Median of {config.R7_N} UCI lab mix pairs"),
        _own("R7_P10", "Warn if 7-day result < fck * this", config.R7_P10, "-",
             "10th percentile of the same pairs: below a slow mix that only just meets fck"),
        _own("SLUMP_MIN", "Lowest slump accepted at discharge", config.SLUMP_MIN_MM, "mm",
             "Project specification 125 mm for pumped ready-mix, with the IS 4926 Cl. 6.2.1 "
             "tolerance of 25 mm; test method IS 1199 Part 2"),
        _own("SLUMP_MAX", "Highest slump accepted at discharge", config.SLUMP_MAX_MM, "mm",
             "Project specification 125 mm for pumped ready-mix, with the IS 4926 Cl. 6.2.1 "
             "tolerance of 25 mm; test method IS 1199 Part 2"),
        _own("CUSUM_K", "CUSUM slack, in standard deviations", config.CUSUM_K, "s",
             "Tuned to notice a drift of about one s (NIST e-Handbook 6.3.2.3.1)"),
        _own("CUSUM_H", "CUSUM signals below this", config.CUSUM_H, "s",
             "Lower-sided decision limit (NIST e-Handbook 6.3.2.3.1)"),
        _own("CUSUM_EARLY_WATCH", "Second CUSUM on 28-day strength predicted as 7-day result / this",
             config.R7_MEDIAN, "-", "Earlier but noisier warning of a weakening supplier; never used for acceptance"),
    ]
    return out
