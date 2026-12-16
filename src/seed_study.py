"""Drift detection on many simulated sites, so that no claim rests on one seed.

Run on its own (a few minutes):  python -m src.seed_study
"""
import pandas as pd

import config
from src import simulate_site, validate

METHODS = ["28D", "7D_PREDICTED", "TABLE11"]


def _one_seed(seed):
    """One row per method for the site of this seed and for its clean twin."""
    data, twin = simulate_site.generate(), simulate_site.generate(shifts=False)
    planted, clean = validate.drift_timing(data), validate.drift_timing(twin)
    series = validate.cusum_frame(validate.sample_table(data))
    others = series[series["supplier_id"] != config.DRIFT_SUPPLIER]
    rows = []
    for method in METHODS:
        alarms = None
        if method != "TABLE11":
            hit = others[others["basis"] == method].groupby("supplier_id")["is_signal"].any()
            alarms = int(hit.sum()), len(hit)
        found, table11 = planted[method], planted["TABLE11"]
        rows.append({"seed": seed, "method": method, "detected": found is not None,
                     "before_table11": bool(found and (table11 is None or found < table11)),
                     "detected_without_drift": clean[method] is not None,
                     "alarmed": alarms and alarms[0], "suppliers": alarms and alarms[1]})
    return rows


def run_seeds(seeds):
    """Seeds where a planted problem cannot be placed are skipped (not counted)."""
    keep, rows = config.SEED, []
    try:
        for seed in seeds:
            config.SEED = seed
            try:
                rows += _one_seed(seed)
            except (StopIteration, IndexError):
                continue
    finally:
        config.SEED = keep
    return pd.DataFrame(rows)


def summarise(rows):
    out = []
    for method in METHODS:
        g = rows[rows["method"] == method]
        pct = lambda column: round(100 * g[column].mean())
        out.append({"method": method, "sites": len(g), "detected_pct": pct("detected"),
                    "before_table11_pct": None if method == "TABLE11" else pct("before_table11"),
                    "detected_without_drift_pct": pct("detected_without_drift"),
                    "false_alarm_pct": None if method == "TABLE11"
                    else round(100 * g["alarmed"].sum() / g["suppliers"].sum())})
    return pd.DataFrame(out, dtype=object)


def main():
    rows = run_seeds(range(config.STUDY_SEEDS))
    table = summarise(rows).fillna("-")
    used = rows["seed"].nunique()
    text = f"""# Drift detection across {used} simulated sites

SIMULATED DATA. Seeds 0 to {config.STUDY_SEEDS - 1}; {config.STUDY_SEEDS - used} skipped because a
planted problem could not be placed. k = {config.CUSUM_K}, h = {config.CUSUM_H}, not tuned.

{validate._md(table)}

- detected_pct: sites where the method flags supplier C on a drifted pour.
- before_table11_pct: sites where it does so before any failed Table 11 group that
  holds a drifted result (or Table 11 never fails).
- detected_without_drift_pct: the same count on the clean twin, so how often it
  would have "detected" a drift that is not there.
- false_alarm_pct: share of the suppliers with no drift that signal at least once.
"""
    (config.OUTPUT_DIR / "seed_study.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
