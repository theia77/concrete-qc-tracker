"""Run the whole pipeline: python run_all.py

Steps are added here phase by phase (see CLAUDE.md section 10).
"""
import config
from src import build_db, cusum, simulate_site, uci_analysis, validate

STEPS = [  # (name, function), in run order
    ("UCI analysis", uci_analysis.run),
    ("Database", build_db.run),
    ("Simulated site", simulate_site.run),
    ("Checks and CUSUM", cusum.run),
    ("Validation report", validate.run),
]


def main():
    if not config.RAW_UCI_CSV.exists():
        raise SystemExit(f"Missing raw data file: {config.RAW_UCI_CSV}")
    for name, step in STEPS:
        print(f"== {name}")
        step()
    print(f"{len(STEPS)} pipeline steps run.")


if __name__ == "__main__":
    main()
