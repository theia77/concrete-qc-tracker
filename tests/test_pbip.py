"""The Power BI project matches MODEL.md, and every visual points at real fields."""
import csv
import json

import pytest

import config
from src import build_pbip
from src.dashboard import SIM, SUPPLIER_COLOURS


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    out = tmp_path_factory.mktemp("pbip")
    build_pbip.build(out_dir=out, csv_dir=config.POWERBI_DIR)
    model = json.loads((out / "ConcreteQC.SemanticModel" / "model.bim").read_text(encoding="utf-8"))["model"]
    visuals = {p.parent.parent.parent.name + "/" + p.parent.name: json.loads(p.read_text(encoding="utf-8"))
               for p in (out / "ConcreteQC.Report" / "definition" / "pages").rglob("visual.json")}
    return out, model, visuals


def _columns(model):
    return {(t["name"], c["name"]) for t in model["tables"] for c in t["columns"]}


def _measures(model):
    return {m["name"] for t in model["tables"] for m in t.get("measures", [])}


def _field_refs(obj):
    """Yield ("Column" | "Measure", table, name) for every field reference by table name."""
    if isinstance(obj, dict):
        for kind in ("Column", "Measure"):
            ref = obj.get(kind)
            if isinstance(ref, dict) and "Entity" in ref.get("Expression", {}).get("SourceRef", {}):
                yield kind, ref["Expression"]["SourceRef"]["Entity"], ref["Property"]
        for v in obj.values():
            yield from _field_refs(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _field_refs(v)


def test_model_has_every_csv_and_the_documented_measures(project):
    _, model, _ = project
    tables = {t["name"] for t in model["tables"]}
    assert {p.stem for p in config.POWERBI_DIR.glob("*.csv")} <= tables
    assert "Measures" not in tables, "Power BI reserves the table name Measures"
    assert build_pbip.MEASURE_TABLE in tables
    for name in ("Pass Rate % (28-day)", "Results Below fck", "Invalid Samples", "Pours on Hold",
                 "Pours to Investigate", "Avg Strength vs Target", "7-Day Warnings", "Supplier Share",
                 "Total Pours", "Worst Status", "Status Colour"):
        assert name in _measures(model)


def test_relationships_follow_model_md(project):
    _, model, _ = project
    rels = model["relationships"]
    assert len(rels) == 12
    cols = _columns(model)
    for r in rels:
        assert (r["fromTable"], r["fromColumn"]) in cols and (r["toTable"], r["toColumn"]) in cols
    inactive = [(r["fromTable"], r["fromColumn"]) for r in rels if not r["isActive"]]
    assert inactive == [("v_pour_status", "cast_date")]


def test_csv_folder_parameter(project):
    _, model, _ = project
    expr = next(e for e in model["expressions"] if e["name"] == "CsvFolder")["expression"]
    assert build_pbip.EXAMPLE_CSV_FOLDER in expr and "IsParameterQuery = true" in expr


def test_no_local_path_is_published(project):
    out, _, _ = project
    local = [str(config.ROOT), str(config.ROOT).replace("\\", "\\\\"), str(config.ROOT).replace("\\", "\\" * 4)]
    for path in (p for p in out.rglob("*") if p.is_file()):
        text = path.read_text(encoding="utf-8")
        assert not any(p in text for p in local), path.name


def test_every_visual_field_exists(project):
    _, model, visuals = project
    cols, measures = _columns(model), _measures(model)
    n = 0
    for name, v in visuals.items():
        for kind, table, field in _field_refs(v):
            n += 1
            if kind == "Measure":
                assert table == build_pbip.MEASURE_TABLE and field in measures, (name, field)
            else:
                assert (table, field) in cols, (name, table, field)
    assert n > 50


def test_pages_and_simulated_titles(project):
    _, _, visuals = project
    assert {k.split("/")[0] for k in visuals} == {"overview", "supplier_quality", "pour_drilldown"}
    for name, v in visuals.items():
        vis = v["visual"]
        if vis["visualType"] == "textbox":
            text = vis["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["value"]
            assert SIM in text, name
        elif vis["visualType"] not in ("card", "slicer"):
            title = vis["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"]
            assert SIM in title, name


def test_supplier_colours_are_fixed(project):
    _, _, visuals = project
    for name, v in visuals.items():
        for dp in v["visual"].get("objects", {}).get("dataPoint", []):
            cmp_ = dp["selector"]["data"][0]["scopeId"]["Comparison"]
            if cmp_["Left"]["Column"]["Property"] == "supplier_id":
                supplier = cmp_["Right"]["Literal"]["Value"].strip("'")
                colour = dp["properties"]["fill"]["solid"]["color"]["expr"]["Literal"]["Value"].strip("'")
                assert colour == SUPPLIER_COLOURS[supplier], name


def test_strength_charts_plot_one_dot_per_result():
    """The overview strength charts use arrival_time as x so that no two results share a point."""
    with (config.POWERBI_DIR / "v_sample_results.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["age_days"] == "28" and r["status"] == "VALID"]
    assert len({r["arrival_time"] for r in rows}) == len(rows)
