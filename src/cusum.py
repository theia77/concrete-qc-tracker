"""Lower one-sided CUSUM per supplier (OWN RULE; NIST/SEMATECH e-Handbook 6.3.2.3)."""
import pandas as pd

import config

QUERY = """
SELECT r.supplier_id, r.sample_id, r.pour_id, r.grade, r.test_date,
       (r.mean_mpa - m.target_mean_mpa) / m.assumed_sd_mpa AS z
FROM v_sample_results r JOIN mixes m ON m.mix_id = r.mix_id
WHERE r.age_days = ? AND r.is_valid = 1
ORDER BY r.supplier_id, r.test_date, r.arrival_time, r.sample_id
"""


def lower_cusum(z_values):
    """C = min(0, C_prev + z + k). The sum is not reset after a signal."""
    total, out = 0.0, []
    for z in z_values:
        total = min(0.0, total + z + config.CUSUM_K)
        out.append(total)
    return out


def write(con):
    """Create and fill the table supplier_cusum."""
    frame = pd.read_sql(QUERY, con, params=(config.ACCEPT_AGE_DAYS,))
    with con:
        con.execute("DROP TABLE IF EXISTS supplier_cusum")
        con.execute("""CREATE TABLE supplier_cusum (
            supplier_id TEXT NOT NULL REFERENCES suppliers (supplier_id),
            seq INTEGER NOT NULL, sample_id TEXT NOT NULL REFERENCES samples (sample_id),
            pour_id TEXT NOT NULL, grade TEXT NOT NULL, test_date TEXT NOT NULL,
            z REAL NOT NULL, cusum REAL NOT NULL, is_signal INTEGER NOT NULL,
            PRIMARY KEY (supplier_id, seq)) STRICT""")
        for supplier, g in frame.groupby("supplier_id", sort=True):
            rows = [(supplier, i, r.sample_id, r.pour_id, r.grade, r.test_date, float(r.z), c,
                     int(c < config.CUSUM_H))
                    for i, (r, c) in enumerate(zip(g.itertuples(), lower_cusum(g["z"])), 1)]
            con.executemany("INSERT INTO supplier_cusum VALUES (?,?,?,?,?,?,?,?,?)", rows)
    return frame


def run():
    from src import build_db
    con = build_db.connect(config.DB_PATH)
    write(con)
    print(pd.read_sql("""SELECT supplier_id, COUNT(*) results, MIN(cusum) lowest,
                         MIN(CASE WHEN is_signal THEN test_date END) first_signal
                         FROM supplier_cusum GROUP BY supplier_id""", con).to_string(index=False))
    print(pd.read_sql("SELECT status, COUNT(*) pours, SUM(volume_m3) m3 FROM v_pour_status "
                      "GROUP BY status ORDER BY status", con).to_string(index=False))
    con.close()
