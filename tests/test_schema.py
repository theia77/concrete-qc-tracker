import sqlite3

import pytest

import config
from src import build_db


@pytest.fixture
def con(tmp_path):
    c = build_db.build(tmp_path / "t.db")
    yield c
    c.close()


def seed(con):
    """One valid supplier, mix, two pours and one truck on each."""
    con.execute("INSERT INTO suppliers VALUES ('A','Plant A','x',0.9)")
    con.execute("INSERT INTO mixes VALUES ('M30','M30',30,5,38.25,100,150,0.5)")
    for pour in ("P1", "P2"):
        con.execute("INSERT INTO pours VALUES (?,?,1,'slab_beam','M30','A',60,1)", (pour, "2025-03-03"))
    con.execute("INSERT INTO deliveries VALUES ('T1','P1','2025-03-03T09:00',7,125,1)")
    con.execute("INSERT INTO deliveries VALUES ('T2','P2','2025-03-03T10:00',7,125,1)")
    con.execute("INSERT INTO deliveries VALUES ('T3','P1','2025-03-03T11:00',7,125,1)")
    con.execute("INSERT INTO deliveries VALUES ('TR','P1','2025-03-03T12:00',7,200,0)")  # rejected
    con.execute("INSERT INTO samples VALUES ('S1','P1','T1',1)")
    con.execute("INSERT INTO cubes VALUES ('C0','S1',7,1,'2025-03-10',24.0)")


def test_valid_rows_are_accepted(con):
    seed(con)
    con.execute("INSERT INTO cubes VALUES ('C1','S1',28,1,'2025-03-31',36.5)")


@pytest.mark.parametrize("sql", [
    "INSERT INTO cubes VALUES ('C9','S1',14,1,'2025-03-17',30)",     # age not 7/28/56
    "INSERT INTO cubes VALUES ('C9','S1',28,1,'2025-03-31',0)",      # strength not > 0
    "INSERT INTO cubes VALUES ('C9','S1',28,1,'2025-03-31','N/A')",  # strength not a number
    "INSERT INTO cubes VALUES ('C9','S1',28,1,'31-03-2025',30)",     # date not ISO
    "INSERT INTO cubes VALUES ('C9','NOPE',28,1,'2025-03-31',30)",   # unknown sample
    "INSERT INTO cubes VALUES ('C9','S1',7,1,'2025-03-10',24)",      # same cube twice
    "INSERT INTO deliveries VALUES ('T9','P1','2025-03-03T13:00',7,301,1)",       # slump > 300
    "INSERT INTO pours VALUES ('P9','2025-03-03',1,'slab_beam','M30','Z',60,1)",  # unknown supplier
    "INSERT INTO mixes VALUES ('X','m30',30,5,38.25,100,150,0.5)",   # grade does not match fck
    "INSERT INTO samples VALUES ('S9','P1','T2',2)",                 # truck of another pour
    "INSERT INTO samples VALUES ('S9','P1','T3',1)",                 # repeated sample number
    "INSERT INTO samples VALUES ('S9','P1','T1',2)",                 # truck sampled twice
    "INSERT INTO samples VALUES ('S9','P1','TR',2)",                 # truck was not placed
    "INSERT INTO rules VALUES ('X','x',NULL,'-','OWN RULE',0,NULL,'why')",        # missing number
])
def test_bad_rows_are_rejected(con, sql):
    seed(con)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute(sql)


def test_rules_carry_the_config_values(con):
    value = dict(con.execute("SELECT rule_id, threshold FROM rules"))
    assert value["TARGET_MEAN_K"] == config.TARGET_MEAN_K
    assert value["SD_ASSUMED_M30"] == config.ASSUMED_SD_MPA[30]
    assert value["TARGET_X_M40"] == config.TARGET_MEAN_X_MPA[40]
    assert value["VALIDITY_MAX_DEV"] == config.MAX_CUBE_DEVIATION_PCT
    assert value["T11_MEAN_MARGIN"] == config.TABLE11_MEAN_MARGIN_MPA
    assert value["R7_P10"] == config.R7_P10
    assert value["CUSUM_H"] == config.CUSUM_H


def test_every_rule_states_its_source(con):
    rows = con.execute("SELECT rule_id, source_clause, is_code, checked, rationale FROM rules").fetchall()
    for rule_id, clause, is_code, checked, rationale in rows:
        if is_code:
            assert clause.startswith("IS "), rule_id
            assert checked in ("A", "B", "C"), rule_id
        else:
            assert clause == "OWN RULE" and rationale, rule_id


def test_sampling_bands_match_config(con):
    rows = con.execute("SELECT max_volume_m3, samples FROM sampling_bands ORDER BY 1").fetchall()
    assert rows == [(float(v), n) for v, n in config.SAMPLING_BANDS]


def test_uci_tables_loaded(con):
    assert con.execute("SELECT COUNT(*) FROM uci_clean").fetchone()[0] == 992
    assert con.execute("SELECT COUNT(*) FROM uci_ratios").fetchone()[0] == 114


def test_rebuild_gives_identical_rows(tmp_path):
    def dump(path):
        c = build_db.build(path)
        try:
            return list(c.iterdump())
        finally:
            c.close()
    assert dump(tmp_path / "a.db") == dump(tmp_path / "a.db")
