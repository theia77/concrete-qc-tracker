"""Phase 8: Power BI exports, the model document and the HTML preview."""
import re
from datetime import date

import pandas as pd
import pytest

import config
from src import build_db, cusum, dashboard, export_powerbi, simulate_site


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("export")
    con = build_db.build(folder / "site.db")
    simulate_site.load(con, simulate_site.generate())
    cusum.write(con)
    counts = export_powerbi.export(con, folder / "powerbi")
    yield con, folder / "powerbi", counts
    con.close()


def views(con):
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'view'")]


def test_one_csv_per_view_and_table(site):
    con, out, counts = site
    for name in views(con) + list(export_powerbi.TABLES):
        assert (out / f"{name}.csv").exists(), name
        rows = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        assert counts[name] == rows == len(pd.read_csv(out / f"{name}.csv")), name


def test_result_key_joins_cubes_to_sample_results(site):
    _, out, _ = site
    results = pd.read_csv(out / "v_sample_results.csv")
    cubes = pd.read_csv(out / "cubes.csv")
    assert results["result_key"].is_unique
    assert set(cubes["result_key"]) <= set(results["result_key"])


def test_calendar_is_contiguous_and_covers_every_date():
    cal = export_powerbi.calendar(date(2025, 1, 30), date(2025, 3, 2))
    days = pd.to_datetime(cal["date"])
    assert days.is_unique and days.is_monotonic_increasing
    assert (days.diff().dropna() == pd.Timedelta(days=1)).all()
    assert days.min() == pd.Timestamp("2025-01-01")    # whole months, so month visuals start clean
    assert days.max() == pd.Timestamp("2025-03-31")
    feb = cal[cal["date"] == "2025-02-09"].iloc[0]
    assert feb["month_key"] == "2025-02" and feb["weekday"] == "Sun" and feb["is_sunday"] == 1


def test_calendar_export_spans_pours_and_tests(site):
    con, out, _ = site
    cal = pd.read_csv(out / "calendar.csv")
    first = con.execute("SELECT MIN(cast_date) FROM pours").fetchone()[0]
    last = con.execute("SELECT MAX(test_date) FROM cubes").fetchone()[0]
    assert cal["date"].min() <= first and cal["date"].max() >= last


def test_measures_match_sql(site):
    con, out, _ = site
    m = dashboard.measures(export_powerbi.load(out))
    one = lambda sql: con.execute(sql).fetchone()[0]
    assert m["pours_on_hold"] == one("SELECT COUNT(*) FROM v_pour_status WHERE status = 'HOLD'")
    assert m["pours_to_investigate"] == one("SELECT COUNT(*) FROM v_pour_status WHERE status = 'INVESTIGATE'")
    assert m["invalid_samples"] == one("SELECT COUNT(*) FROM v_sample_results WHERE status = 'INVALID'")
    assert m["warnings_7d"] == one("SELECT SUM(is_warning) FROM v_7day_warning")
    assert m["below_fck"] == one(
        "SELECT COUNT(*) FROM v_sample_results WHERE age_days = 28 AND status = 'VALID' AND mean_mpa < fck_mpa")
    passed = one("SELECT COUNT(*) FROM v_sample_verdicts WHERE verdict = 'PASS'")
    judged = one("SELECT COUNT(*) FROM v_sample_verdicts WHERE verdict IN ('PASS', 'FAIL')")
    assert m["pass_rate_pct"] == pytest.approx(100 * passed / judged)
    gap = one("""SELECT AVG(r.mean_mpa - x.target_mean_mpa) FROM v_sample_results r
                 JOIN mixes x ON x.mix_id = r.mix_id WHERE r.age_days = 28 AND r.status = 'VALID'""")
    assert m["avg_vs_target_mpa"] == pytest.approx(gap)
    share = m["supplier_share_pct"]
    assert sum(share.values()) == pytest.approx(100)
    total = one("SELECT SUM(volume_m3) FROM pours")
    a = one("SELECT SUM(volume_m3) FROM pours WHERE supplier_id = 'A'")
    assert share["A"] == pytest.approx(100 * a / total)


def test_model_document_lists_measures_and_existing_tables(site):
    _, out, _ = site
    text = (config.ROOT / "powerbi" / "MODEL.md").read_text(encoding="utf-8")
    for measure in ("Pass Rate % (28-day)", "Results Below fck", "Invalid Samples", "Pours on Hold",
                    "Pours to Investigate", "Avg Strength vs Target", "7-Day Warnings", "Supplier Share"):
        assert f"{measure} =" in text, measure
    # every table named in the relationships section is an exported CSV
    section = text.split("## Relationships")[1].split("\n## ")[0]
    for table in set(re.findall(r"`(\w+)\[\w+\]`", section)):
        assert (out / f"{table}.csv").exists(), table


def test_dashboard_has_three_pages_and_simulated_titles(site, tmp_path):
    _, out, _ = site
    path = tmp_path / "dashboard.html"
    figures = dashboard.write(export_powerbi.load(out), path)
    html = path.read_text(encoding="utf-8")
    for page in ("overview", "suppliers", "pours"):
        assert f'id="{page}"' in html
    assert figures
    for fig in figures:
        assert "SIMULATED SITE DATA" in fig.layout.title.text
    assert html.count("<details") >= len(figures)          # a table view under every chart
    assert (tmp_path / "plotly.min.js").exists()
