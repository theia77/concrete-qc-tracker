"""Create the SQLite database: schema, rules (from config) and UCI lab tables."""
import sqlite3
from pathlib import Path

import pandas as pd

import config
from src import rule_register, rules

MIN_SQLITE = (3, 44, 0)  # ordered group_concat (STRICT needs 3.37, windows 3.25)


def connect(path):
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def build(path=None):
    """Rebuild the database from scratch and return an open connection."""
    if sqlite3.sqlite_version_info < MIN_SQLITE:
        raise RuntimeError(f"SQLite {sqlite3.sqlite_version} is older than 3.44")
    if config.R7_P10 is None:
        raise RuntimeError("Run the UCI analysis first: R7 values are missing")
    path = Path(path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)

    con = connect(path)
    for script in sorted(config.SQL_DIR.glob("*.sql")):  # tables first, then numbered views
        con.executescript(script.read_text(encoding="utf-8"))
    with con:
        con.executemany("INSERT INTO rules VALUES (?,?,?,?,?,?,?,?)", rule_register.rows())
        con.executemany("INSERT INTO sampling_bands VALUES (?,?)", config.SAMPLING_BANDS)
        con.executemany("INSERT INTO actions VALUES (?,?)",
                        [(s, rules.recommended_action(s)) for s in ("HOLD", "INVESTIGATE")])
        for table in ("uci_clean", "uci_ratios"):
            frame = pd.read_csv(config.PROCESSED_DIR / f"{table}.csv")
            columns = ",".join(frame.columns)
            marks = ",".join("?" * len(frame.columns))
            con.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})",
                            frame.astype(object).to_numpy().tolist())
    return con


def run():
    con = build()
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("rules", "sampling_bands", "uci_clean", "uci_ratios")}
    con.close()
    print(f"{config.DB_PATH.name}: " + ", ".join(f"{t} {n}" for t, n in counts.items()))
