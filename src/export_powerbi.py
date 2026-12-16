"""CSV exports for Power BI (CLAUDE.md s.8.1): one CSV per view, the base tables
and a generated calendar. The model built on them is in powerbi/MODEL.md.
"""
from datetime import date
from pathlib import Path

import pandas as pd

import config

# Base tables exported next to the views: dimensions, detail facts and the CUSUM.
TABLES = ("suppliers", "mixes", "pours", "deliveries", "samples", "cubes",
          "supplier_cusum", "rules", "actions")

# One sample is tested at two ages, so sample_id alone does not identify a result.
# This key joins each cube to its row in v_sample_results.
RESULT_KEY = "sample_id || '-' || age_days AS result_key"
WITH_KEY = {"cubes", "v_sample_results"}


def calendar(first, last):
    """One row per day, from the 1st of first's month to the last day of last's month."""
    start = pd.Timestamp(first).to_period("M").start_time
    end = pd.Timestamp(last).to_period("M").end_time.normalize()
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame({
        "date": days.strftime("%Y-%m-%d"),
        "year": days.year,
        "month_no": days.month,
        "month_name": days.strftime("%b"),
        "month_key": days.strftime("%Y-%m"),
        "iso_week": days.isocalendar().week.to_numpy(),
        "weekday": days.strftime("%a"),
        "is_sunday": (days.day_of_week == 6).astype(int),   # no pours on Sundays (s.6.1)
    })


def _views(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'view' ORDER BY name")]


def export(con, out_dir=None):
    """Write every view, every table in TABLES and calendar.csv. Returns rows per file."""
    out = Path(out_dir or config.POWERBI_DIR)
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name in list(TABLES) + _views(con):
        extra = f", {RESULT_KEY}" if name in WITH_KEY else ""
        frame = pd.read_sql(f"SELECT *{extra} FROM {name}", con)
        frame.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
        counts[name] = len(frame)
    first = con.execute("SELECT MIN(cast_date) FROM pours").fetchone()[0]
    last = con.execute("SELECT MAX(test_date) FROM cubes").fetchone()[0]
    cal = calendar(date.fromisoformat(first), date.fromisoformat(last))
    cal.to_csv(out / "calendar.csv", index=False, lineterminator="\n")
    counts["calendar"] = len(cal)
    return counts


def load(out_dir=None):
    """Read every exported CSV back, keyed by file name."""
    out = Path(out_dir or config.POWERBI_DIR)
    return {p.stem: pd.read_csv(p) for p in sorted(out.glob("*.csv"))}


def run():
    from src import build_db
    con = build_db.connect(config.DB_PATH)
    counts = export(con)
    con.close()
    print(f"{len(counts)} CSV files in {config.POWERBI_DIR.relative_to(config.ROOT)}: "
          f"{sum(counts.values())} rows")
