"""IS 456 checks and the tracker's own rules, as pure functions.

Thresholds come from config.py at call time. Clause numbers are on each function.
"""
import math
from statistics import mean, stdev, variance

import config

EPS = 1e-9  # so that a value exactly on a limit is not lost to floating point

FAIL_REASONS = {"GROUP_MEAN_FAIL", "INDIVIDUAL_FAIL"}
HOLD_REASONS = {"EARLY_WARNING_7D", "SLUMP_PLACED", "INVALID_SAMPLE",
                "INCOMPLETE_SAMPLE", "UNDER_SAMPLED"}
INFO_REASONS = {"GROUP_INCOMPLETE"}


def assumed_sd(fck):
    """IS 456 Table 8, plus 1 N/mm2 where site control is weak."""
    add = config.WEAK_SITE_CONTROL_ADD_MPA if config.WEAK_SITE_CONTROL else 0.0
    return config.ASSUMED_SD_MPA[fck] + add


def sd_used(fck, results):
    """IS 456 Cl. 9.2.4: established s from 30 results, else Table 8. -> (s, source)"""
    if len(results) >= config.MIN_RESULTS_FOR_ESTABLISHED_SD:
        return stdev(results), "established"
    return assumed_sd(fck), "assumed"


def target_mean(fck, sd):
    """IS 10262:2019 Cl. 4.2."""
    return max(fck + config.TARGET_MEAN_K * sd, fck + config.TARGET_MEAN_X_MPA[fck])


def required_samples(volume_m3):
    """IS 456 Cl. 15.2.2. A fractional volume falls in the next band up."""
    if volume_m3 <= 0:
        raise ValueError("Volume must be positive")
    for upper, samples in config.SAMPLING_BANDS:
        if volume_m3 <= upper:
            return samples
    top, at_top = config.SAMPLING_BANDS[-1]
    return at_top + math.ceil((volume_m3 - top) / config.SAMPLING_EXTRA_STEP_M3 - EPS)


def sample_result(cubes_mpa):
    """IS 456 Cl. 15.3 and 15.4: average of 3 specimens, invalid beyond 15%."""
    avg = mean(cubes_mpa)
    worst = max(abs(c - avg) for c in cubes_mpa)
    if len(cubes_mpa) != config.CUBES_PER_SAMPLE:
        status = "INCOMPLETE"
    elif 100 * worst > config.MAX_CUBE_DEVIATION_PCT * avg + EPS:
        status = "INVALID"
    else:
        status = "VALID"
    return {"mean_mpa": avg, "max_dev_pct": 100 * worst / avg, "status": status}


def required_group_mean(fck, sd):
    """IS 456 Table 11 (Amendment 4), column 2."""
    step = config.TABLE11_ROUND_TO_MPA
    margin = math.floor(config.TABLE11_SD_FACTOR * sd / step + 0.5 + EPS) * step
    return fck + max(margin, config.TABLE11_MEAN_MARGIN_MPA)


def table11_groups(results_mpa, fck, sd):
    """IS 456 Cl. 16.1. results_mpa: valid 28-day sample results of one grade, in order.

    Each result is checked individually even while its group is still incomplete.
    """
    size = config.TABLE11_GROUP_SIZE
    required = required_group_mean(fck, sd)
    floor = fck - config.TABLE11_INDIVIDUAL_MARGIN_MPA
    out = []
    for start in range(0, len(results_mpa), size):
        chunk = results_mpa[start:start + size]
        individual_ok = [r >= floor - EPS for r in chunk]
        full = len(chunk) == size
        mean_ok = mean(chunk) >= required - EPS if full else None
        if not full:
            status = "PENDING"
        else:
            status = "PASS" if mean_ok and all(individual_ok) else "FAIL"
        out.append({"group_no": start // size + 1, "indices": list(range(start, start + len(chunk))),
                    "mean_mpa": mean(chunk), "required_mean_mpa": required,
                    "mean_ok": mean_ok, "individual_ok": individual_ok, "status": status})
    return out


def expected_7day(fck, sd):
    """OWN RULE: target mean x median 7/28 ratio of OPC lab mixes."""
    return target_mean(fck, sd) * config.R7_MEDIAN


def early_warning(result_7d_mpa, fck):
    """OWN RULE, never an acceptance rule (IS 456 Cl. 15.1.1: 28 days decides).

    Line = fck x R7_P10: what a slow (10th percentile) OPC mix that only just
    reaches fck at 28 days would show at 7 days.
    """
    return result_7d_mpa < fck * config.R7_P10 - EPS


def slump_status(slump_mm, low_mm, high_mm, placed):
    """Project specification with the IS 4926 Cl. 6.2.1 tolerance; tested to IS 1199 Part 2."""
    if low_mm <= slump_mm <= high_mm:
        return "IN_RANGE"
    return "HOLD" if placed else "REJECT_TRUCK"


def pour_status(reasons, sample_verdicts):
    """OWN classification. sample_verdicts: PASS, FAIL or PENDING for each 28-day sample."""
    unknown = set(reasons) - FAIL_REASONS - HOLD_REASONS - INFO_REASONS
    if unknown:
        raise ValueError(f"Unknown reason codes: {sorted(unknown)}")
    if set(reasons) & FAIL_REASONS:
        return "INVESTIGATE"
    passed = bool(sample_verdicts) and all(v == "PASS" for v in sample_verdicts)
    holds = set(reasons) & HOLD_REASONS
    if passed:
        holds.discard("EARLY_WARNING_7D")  # OWN RULE: a full 28-day pass answers the warning
    if holds:
        return "HOLD"
    return "ACCEPT" if passed else "PENDING_28D"


def recommended_action(status):
    if status == "HOLD":
        return (f"Keep spare cubes for a {config.LATE_AGE_DAYS}-day test. "
                "Do not strip props early. Inform the PMC.")
    if status == "INVESTIGATE":
        return (
            "1. Stop further loading of the element and inform the PMC. "
            f"2. Take at least {config.CORE_MIN_COUNT} cores (IS 456 Cl. 17.3 as amended in 2024, "
            "Cl. 17.4; IS 516 Part 4). Average equivalent cube strength must be >= "
            f"{config.CORE_MEAN_MIN_FRACTION:.0%} of the specified grade strength and no core "
            f"< {config.CORE_SINGLE_MIN_FRACTION:.0%}. "
            "3. UPV (IS 516 Part 5 Sec 1) and rebound hammer (Sec 4) together can help show the "
            "extent; they do not replace the cores. "
            "4. If the cores fail, refer to the structural designer. A load test (Cl. 17.6) may "
            "be added where considered necessary."
        )
    return ""


def affected_concrete(deliveries, sampled_truck_ids):
    """IS 456 Cl. 16.3: placed batches of the same grade from the first to the last sample.

    Pass one truck id for a failed individual result (only its batch is at risk).
    """
    wanted = set(sampled_truck_ids)
    sampled = [d for d in deliveries if d["truck_id"] in wanted]
    grades = {d["grade"] for d in sampled}
    if len(sampled) != len(wanted) or len(grades) != 1:
        raise ValueError("Sampled trucks must all exist and be of one grade")
    first = min(d["arrival_time"] for d in sampled)
    last = max(d["arrival_time"] for d in sampled)
    hit = sorted((d for d in deliveries
                  if d["placed"] and d["grade"] in grades and first <= d["arrival_time"] <= last),
                 key=lambda d: (d["arrival_time"], d["truck_id"]))
    return {"truck_ids": [d["truck_id"] for d in hit],
            "pour_ids": sorted({d["pour_id"] for d in hit}),
            "volume_m3": sum(d["volume_m3"] for d in hit)}


def warning_scorecard(pairs):
    """pairs: (warned at 7 days, failed at 28 days or None if not yet tested)."""
    out = dict.fromkeys(["caught", "false_alarm", "missed", "quiet_and_passed", "awaiting_28d"], 0)
    for warned, failed in pairs:
        if failed is None:
            key = "awaiting_28d"
        elif warned:
            key = "caught" if failed else "false_alarm"
        else:
            key = "missed" if failed else "quiet_and_passed"
        out[key] += 1
    return out


def scatter(samples):
    """Scatter between cubes of a sample (casting and testing) against scatter
    between sample averages (batches). samples: one list of cube strengths each.
    """
    multi = [s for s in samples if len(s) > 1]
    within = math.sqrt(sum(variance(s) * (len(s) - 1) for s in multi)
                       / sum(len(s) - 1 for s in multi))
    return {"within_sample_sd_mpa": within,
            "between_sample_sd_mpa": stdev([mean(s) for s in samples])}
