"""Write the Power BI project (powerbi/ConcreteQC.pbip): semantic model and 3 report pages.

The model is built from powerbi/MODEL.md, so the doc and the .pbip cannot drift:
the measures are its ```dax block and the relationships its relationship table.
Column types are read from the CSV values. The report follows the page plan in
MODEL.md, and every chart title carries "SIMULATED SITE DATA".

Open powerbi/ConcreteQC.pbip in Power BI Desktop, set the model parameter CsvFolder
(Transform data > Edit parameters) to this repo's outputs/powerbi folder, and refresh.
The file is published, so it carries an example path, never the builder's own.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import uuid
from pathlib import Path

import config
from src.dashboard import INK, INK_2, SIM, STATUS, SUPPLIER_COLOURS

NAME = "ConcreteQC"
PBI_DIR = config.ROOT / "powerbi"
MODEL_MD = PBI_DIR / "MODEL.md"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
VIS_SCHEMA = f"{SCHEMA}/item/report/definition/visualContainer/2.13.0/schema.json"
PAGE_W, PAGE_H = 1280, 720
SUPPLIERS = sorted(SUPPLIER_COLOURS)
GRADES = ["M30", "M35", "M40"]
MEASURE_TABLE = "QC Measures"  # Power BI reserves the name "Measures"

# Columns whose type MODEL.md states; any other column is typed from its values.
DATE_COLS = {"date", "test_date", "cast_date"}


# --------------------------------------------------------------------------- model
def _infer(values: list[str]) -> str:
    vals = [v for v in values if v != ""]
    if not vals:
        return "string"
    if all(re.fullmatch(r"-?\d+", v) for v in vals):
        return "int64"
    if all(re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", v) for v in vals):
        return "double"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in vals):
        return "dateTime"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?", v) for v in vals):
        return "dateTime:time"
    return "string"


def column_types(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    types = {}
    for i, col in enumerate(header):
        t = _infer([r[i] for r in body])
        if col in DATE_COLS:
            t = "dateTime"
        elif col.endswith(("_mpa", "_m3", "_pct")) or col in ("cusum", "z", "sd_factor"):
            t = "double"
        elif t == "double" and (col in ("age_days", "floor") or col.startswith(("is_", "n_"))):
            t = "int64"
        types[col] = t
    return types


M_TYPE = {"int64": "Int64.Type", "double": "type number", "dateTime": "type date",
          "dateTime:time": "type datetime", "string": "type text"}


def parse_model_md(text: str) -> tuple[list[dict], list[dict]]:
    dax = re.search(r"```dax\n(.*?)```", text, re.S).group(1)
    measures = []
    for block in re.split(r"\n(?=[^\s-][^\n]*=\s*$)", dax.strip(), flags=re.M):
        name, expr = block.split("=", 1)
        measures.append({"name": name.strip(), "expression": expr.strip()})
    rels = []
    for i, m in enumerate(re.finditer(r"\| `(\w+)\[(\w+)\]` \| `(\w+)\[(\w+)\]` \| (yes|\*\*no\*\*)", text)):
        ft, fc, tt, tc, act = m.groups()
        rels.append({"name": f"{ft}_{fc}_{tt}", "fromTable": ft, "fromColumn": fc,
                     "toTable": tt, "toColumn": tc, "isActive": act == "yes"})
    return measures, rels


MEASURE_FORMATS = {"Pass Rate % (28-day)": "0.0", "Avg Strength vs Target": "+0.00;-0.00;0.00",
                   "Supplier Share": "0.0", "Results Below fck": "0", "Invalid Samples": "0",
                   "Pours on Hold": "0", "Pours to Investigate": "0", "7-Day Warnings": "0",
                   "Total Pours": "0"}


EXAMPLE_CSV_FOLDER = r"C:\path\to\concrete-qc-tracker\outputs\powerbi"  # M text needs no escapes


def model_bim(csv_dir: Path) -> dict:
    measures, rels = parse_model_md(MODEL_MD.read_text(encoding="utf-8"))
    for m in measures:
        if m["name"] in MEASURE_FORMATS:
            m["formatString"] = MEASURE_FORMATS[m["name"]]
    tables = []
    for path in sorted(csv_dir.glob("*.csv")):
        t = path.stem
        types = column_types(path)
        m_types = ", ".join(f'{{"{c}", {M_TYPE[ty]}}}' for c, ty in types.items())
        expr = [
            "let",
            f'    Source = Csv.Document(File.Contents(CsvFolder & "\\{t}.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
            "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
            f'    Typed = Table.TransformColumnTypes(Promoted, {{{m_types}}}, "en-US")',
            "in",
            "    Typed",
        ]
        cols = []
        for c, ty in types.items():
            col = {"name": c, "dataType": ty.split(":")[0], "sourceColumn": c, "summarizeBy": "none"}
            if ty == "dateTime":
                col["formatString"] = "yyyy-mm-dd"
            elif ty == "dateTime:time":
                col["formatString"] = "yyyy-mm-dd hh:nn"
            if t == "calendar" and c == "date":
                col["isKey"] = True
            cols.append(col)
        table = {"name": t, "columns": cols,
                 "partitions": [{"name": t, "mode": "import", "source": {"type": "m", "expression": expr}}]}
        if t == "calendar":
            table["dataCategory"] = "Time"
        tables.append(table)
    tables.append({
        "name": MEASURE_TABLE,
        "columns": [{"name": "x", "dataType": "int64", "type": "calculatedTableColumn",
                     "sourceColumn": "[x]", "isHidden": True}],
        "partitions": [{"name": MEASURE_TABLE, "mode": "import",
                        "source": {"type": "calculated", "expression": 'ROW ( "x", 1 )'}}],
        "measures": measures,
    })
    return {
        "compatibilityLevel": 1567,
        "model": {
            "culture": "en-US",
            "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "sourceQueryCulture": "en-US",
            "tables": tables,
            "relationships": rels,
            "expressions": [{
                "name": "CsvFolder", "kind": "m",
                "expression": f'"{EXAMPLE_CSV_FOLDER}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
            }],
            "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"},
                            {"name": "PBI_QueryOrder", "value": json.dumps(["CsvFolder"] + [t["name"] for t in tables[:-1]])}],
        },
    }


# --------------------------------------------------------------------------- report helpers
def lit(v) -> dict:
    if isinstance(v, bool):
        s = "true" if v else "false"
    elif isinstance(v, int):
        s = f"{v}L"
    elif isinstance(v, float):
        s = f"{v}D"
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": s}}}


def colour(hex_: str) -> dict:
    return {"solid": {"color": lit(hex_)}}


def col(table: str, name: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def measure(name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": MEASURE_TABLE}}, "Property": name}}


def agg(table: str, name: str, fn: int) -> dict:
    return {"Aggregation": {"Expression": col(table, name), "Function": fn}}


AVG, MIN, SUM = 1, 3, 0


def proj(field: dict, display: str | None = None) -> dict:
    if "Measure" in field:
        ref = f"{MEASURE_TABLE}.{field['Measure']['Property']}"
        native = field["Measure"]["Property"]
    elif "Column" in field:
        ref = f"{field['Column']['Expression']['SourceRef']['Entity']}.{field['Column']['Property']}"
        native = field["Column"]["Property"]
    else:
        inner = field["Aggregation"]["Expression"]["Column"]
        fn = {0: "Sum", 1: "Avg", 3: "Min"}[field["Aggregation"]["Function"]]
        ref = f"{fn}({inner['Expression']['SourceRef']['Entity']}.{inner['Property']})"
        native = f"{fn} of {inner['Property']}"
    p = {"field": field, "queryRef": ref, "nativeQueryRef": native}
    if display:
        p["displayName"] = display
    return p


def title(text: str, size: int = 11) -> dict:
    return {"title": [{"properties": {"show": lit(True), "text": lit(text), "fontSize": lit(size),
                                      "fontColor": colour(INK), "titleWrap": lit(True)}}]}


def cat_filter(name: str, table: str, column: str, values: list) -> dict:
    return {
        "name": name, "field": col(table, column), "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
                   "Where": [{"Condition": {"In": {
                       "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": column}}],
                       "Values": [[{"Literal": lit(v)["expr"]["Literal"]}] for v in values]}}}]},
        "howCreated": "User",
    }


def series_colour(table: str, column: str, value: str, hex_: str) -> dict:
    return {"properties": {"fill": colour(hex_)},
            "selector": {"data": [{"scopeId": {"Comparison": {
                "ComparisonKind": 0, "Left": col(table, column), "Right": {"Literal": lit(value)["expr"]["Literal"]}}}}]}}


class Page:
    def __init__(self, name: str, display: str):
        self.name, self.display, self.visuals = name, display, []

    def add(self, vid: str, x, y, w, h, visual: dict, filters: list | None = None):
        v = {"$schema": VIS_SCHEMA, "name": vid,
             "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "width": w, "height": h,
                          "tabOrder": len(self.visuals) * 1000},
             "visual": visual}
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)


def textbox(text: str, sub: str) -> dict:
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": text, "textStyle": {"fontFamily": "Segoe UI Semibold", "fontSize": "18pt", "color": INK}}]},
        {"textRuns": [{"value": sub, "textStyle": {"fontFamily": "Segoe UI", "fontSize": "10pt", "color": INK_2}}]},
    ]}}]}}


def header(page: Page, text: str, sub: str):
    page.add("header", 20, 8, PAGE_W - 40, 62, textbox(f"{text} · {SIM}", sub))


def card(m: str) -> dict:
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(measure(m))]}}},
            "objects": {"labels": [{"properties": {"fontSize": lit(22), "color": colour(INK)}}],
                        "categoryLabels": [{"properties": {"show": lit(True), "fontSize": lit(9), "color": colour(INK_2)}}]},
            "visualContainerObjects": {"border": [{"properties": {"show": lit(True), "color": colour("#E1DFDD")}}]}}


def ref_lines(lines: list[tuple[str, float, str, str]]) -> list:
    out = []
    for i, (name, value, hex_, style) in enumerate(lines):
        out.append({"properties": {"show": lit(True), "displayName": lit(name), "value": lit(float(value)),
                                   "lineColor": colour(hex_), "style": lit(style), "transparency": lit(0),
                                   "dataLabelShow": lit(True), "dataLabelColor": colour(hex_),
                                   "dataLabelHorizontalPosition": lit("right" if style == "dotted" else "left"),
                                   "dataLabelText": lit("Name")},
                    "selector": {"id": str(i + 1)}})
    return out


# --------------------------------------------------------------------------- pages
def overview(mixes: dict) -> Page:
    p = Page("overview", "Overview")
    header(p, "Concrete QC: overview",
           "G+22 tower, IS 456 checks on 7- and 28-day cube results. Status by pour; strength by grade.")
    cards = ["Total Pours", "Pours on Hold", "Pours to Investigate", "Pass Rate % (28-day)",
             "Results Below fck", "Invalid Samples", "7-Day Warnings", "Avg Strength vs Target"]
    gap, w = 10, (PAGE_W - 40 - 7 * 10) / 8
    for i, m in enumerate(cards):
        p.add(f"card_{i}", 20 + i * (w + gap), 78, w, 84, card(m))

    status_field = measure("Worst Status")
    p.add("status_matrix", 20, 172, 470, 538, {
        "visualType": "pivotTable",
        "query": {"queryState": {
            "Rows": {"projections": [proj(col("v_pour_status", "floor"), "Floor")]},
            "Columns": {"projections": [proj(col("v_pour_status", "element"), "Element")]},
            "Values": {"projections": [proj(status_field, "Status")]}},
            "sortDefinition": {"sort": [{"field": col("v_pour_status", "floor"), "direction": "Descending"}],
                               "isDefaultSort": False}},
        "objects": {
            "values": [{"properties": {"backColor": {"solid": {"color": {"expr": measure("Status Colour")}}},
                                       "fontColor": colour(INK)},
                        "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"{MEASURE_TABLE}.Worst Status"}}],
            "subTotals": [{"properties": {"rowSubtotals": lit(False), "columnSubtotals": lit(False)}}],
            "grid": [{"properties": {"gridVertical": lit(True), "gridHorizontal": lit(True)}}],
        },
        "visualContainerObjects": title(f"Pour status by floor and element (worst pour in the cell) · {SIM}"),
    })

    y, h = 172, 178
    for i, g in enumerate(GRADES):
        fck, target = mixes[g]["fck_mpa"], mixes[g]["target_mean_mpa"]
        p.add(f"strength_{g}", 500, y + i * (h + 2), 760, h, {
            "visualType": "lineChart",
            "query": {"queryState": {
                "Series": {"projections": [proj(col("v_sample_results", "supplier_id"), "Supplier")]},
                # One dot per result: arrival_time is unique for every valid 28-day result (checked in
                # tests/test_exports.py), so no two results share a point and none is averaged away.
                "Category": {"projections": [proj(col("v_sample_results", "arrival_time"), "Cast (truck arrival)")]},
                "Y": {"projections": [proj(agg("v_sample_results", "mean_mpa", AVG), "28-day result (MPa)")]}}},
            "objects": {
                "dataPoint": [series_colour("v_sample_results", "supplier_id", s, SUPPLIER_COLOURS[s]) for s in SUPPLIERS],
                "y1AxisReferenceLine": ref_lines([
                    (f"target {target:g}", target, INK_2, "dashed"),
                    (f"fck {fck:g}", fck, INK, "solid"),
                    (f"fck − 3 = {fck - 3:g}", fck - 3, STATUS["INVESTIGATE"][0], "dotted")]),
                "legend": [{"properties": {"show": lit(i == 0), "position": lit("Top")}}],
                "categoryAxis": [{"properties": {"axisType": lit("Scalar"), "showAxisTitle": lit(False)}}],
                "valueAxis": [{"properties": {"titleText": lit("MPa")}}],
                # Dots only: a line between results of different days would suggest a trend that is not measured.
                "lineStyles": [{"properties": {"strokeWidth": lit(0), "showMarker": lit(True), "markerSize": lit(5)}}],
            },
            "visualContainerObjects": title(f"{g}: each valid 28-day result by cast time, vs fck, fck − 3 and target mean · {SIM}"),
        }, filters=[cat_filter(f"f_grade_{g}", "v_sample_results", "grade", [g]),
                    cat_filter(f"f_age_{g}", "v_sample_results", "age_days", [28]),
                    cat_filter(f"f_valid_{g}", "v_sample_results", "status", ["VALID"])])
    return p


def supplier_page() -> Page:
    p = Page("supplier_quality", "Supplier quality")
    header(p, "Concrete QC: supplier quality",
           f"Lower CUSUM per RMC plant (k = {config.CUSUM_K}, decision line h = {config.CUSUM_H}, OWN RULE); monthly results by plant.")
    w = (PAGE_W - 40 - 2 * 10) / 3
    for i, s in enumerate(SUPPLIERS):
        p.add(f"cusum_{s}", 20 + i * (w + 10), 78, w, 300, {
            "visualType": "lineChart",
            "query": {"queryState": {
                "Category": {"projections": [proj(col("supplier_cusum", "seq"), "Result no.")]},
                "Series": {"projections": [proj(col("supplier_cusum", "basis"), "Basis")]},
                "Y": {"projections": [proj(agg("supplier_cusum", "cusum", SUM), "Lower CUSUM")]}}},
            "objects": {
                "dataPoint": [series_colour("supplier_cusum", "basis", "28D", SUPPLIER_COLOURS[s]),
                              series_colour("supplier_cusum", "basis", "7D_PREDICTED", "#8A8886")],
                "categoryAxis": [{"properties": {"axisType": lit("Scalar"), "titleText": lit("Result no.")}}],
                # CUSUM is updated once per result, so it is drawn as steps, as in outputs/dashboard.html.
                "lineStyles": [{"properties": {"lineChartType": lit("step"), "interpolationStep": lit("after"),
                                                "strokeWidth": lit(2)}}],
                "y1AxisReferenceLine": ref_lines([(f"decision h = {config.CUSUM_H:g}", config.CUSUM_H,
                                                   STATUS["INVESTIGATE"][0], "dashed")]),
                "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}],
            },
            "visualContainerObjects": title(f"Supplier {s}: lower CUSUM, 28-day and 7-day predicted · {SIM}"),
        }, filters=[cat_filter(f"f_sup_{s}", "supplier_cusum", "supplier_id", [s])])

    charts = [("mean_minus_target_mpa", "Mean − target (MPa)"),
              ("sd_of_margin_mpa", "SD of margin (MPa)"),
              ("pct_below_fck", "% of results below fck")]
    w2 = (PAGE_W - 40 - 3 * 10) / 4
    for i, (c, label) in enumerate(charts):
        p.add(f"monthly_{c}", 20 + i * (w2 + 10), 388, w2, 322, {
            "visualType": "lineChart",
            "query": {"queryState": {
                "Category": {"projections": [proj(col("v_supplier_monthly", "month"), "Month")]},
                "Series": {"projections": [proj(col("v_supplier_monthly", "supplier_id"), "Supplier")]},
                "Y": {"projections": [proj(agg("v_supplier_monthly", c, AVG), label)]}},
                "sortDefinition": {"sort": [{"field": col("v_supplier_monthly", "month"), "direction": "Ascending"}],
                                   "isDefaultSort": False}},
            "objects": {"dataPoint": [series_colour("v_supplier_monthly", "supplier_id", s, SUPPLIER_COLOURS[s]) for s in SUPPLIERS],
                        "legend": [{"properties": {"show": lit(True), "position": lit("Top")}}],
                        "lineStyles": [{"properties": {"showMarker": lit(True)}}]},
            "visualContainerObjects": title(f"{label} by month · {SIM}"),
        })
    p.add("supplier_share", 20 + 3 * (w2 + 10), 388, w2, 322, {
        "visualType": "clusteredBarChart",
        "query": {"queryState": {
            "Category": {"projections": [proj(col("suppliers", "supplier_id"), "Supplier")]},
            "Y": {"projections": [proj(measure("Supplier Share"), "Share of volume (%)")]}},
            "sortDefinition": {"sort": [{"field": col("suppliers", "supplier_id"), "direction": "Ascending"}],
                               "isDefaultSort": False}},
        "objects": {"dataPoint": [series_colour("suppliers", "supplier_id", s, SUPPLIER_COLOURS[s]) for s in SUPPLIERS],
                    "labels": [{"properties": {"show": lit(True), "color": colour(INK)}}]},
        "visualContainerObjects": title(f"Share of poured volume by supplier (%) · {SIM}"),
    })
    return p


def slicer(table: str, column: str, label: str) -> dict:
    return {"visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(col(table, column), label)]}}},
            "objects": {"data": [{"properties": {"mode": lit("Dropdown")}}],
                        "header": [{"properties": {"show": lit(False)}}]},
            "visualContainerObjects": title(label, 10)}


def table_visual(fields: list[tuple], heading: str, sort: dict | None = None) -> dict:
    """fields: (field, display name, width in px, format string or None)."""
    projections, widths = [], []
    for f, d, width, fmt in fields:
        pr = proj(f, d)
        if fmt:
            pr["format"] = fmt
        projections.append(pr)
        widths.append({"properties": {"value": lit(float(width))}, "selector": {"metadata": pr["queryRef"]}})
    v = {"visualType": "tableEx",
         "query": {"queryState": {"Values": {"projections": projections}}},
         "objects": {"columnHeaders": [{"properties": {"wordWrap": lit(True)}}],
                     "values": [{"properties": {"wordWrap": lit(True)}}],
                     "columnWidth": widths},
         "visualContainerObjects": title(heading)}
    if sort:
        v["query"]["sortDefinition"] = {"sort": [{"field": sort, "direction": "Ascending"}], "isDefaultSort": False}
    return v


def drill_page() -> Page:
    p = Page("pour_drilldown", "Pour drill-down")
    header(p, "Concrete QC: pour drill-down",
           "Click a pour to see its cubes. Recommended actions follow IS 456 Cl. 17 and IS 516 (NDT, cores).")
    for i, (t, c, label) in enumerate([("v_pour_status", "status", "Status"),
                                       ("suppliers", "supplier_id", "Supplier"),
                                       ("mixes", "grade", "Grade")]):
        p.add(f"slicer_{c}", 20 + i * 210, 78, 200, 58, slicer(t, c, label))
    vs = "v_pour_status"
    p.add("pour_table", 20, 146, PAGE_W - 40, 320, table_visual([
        (col(vs, "pour_id"), "Pour", 52, None), (col(vs, "cast_date"), "Cast date", 78, None),
        (col(vs, "floor"), "Floor", 42, None), (col(vs, "element"), "Element", 92, None),
        (col("mixes", "grade"), "Grade", 46, None), (col(vs, "supplier_id"), "Supplier", 58, None),
        (col(vs, "volume_m3"), "Volume (m³)", 66, "0"), (col(vs, "status"), "Status", 88, None),
        (col(vs, "reason_codes"), "Reasons", 220, None),
        (col(vs, "recommended_action"), "Recommended action", 455, None)],
        f"Pours with status, reasons and recommended action · {SIM}", sort=col(vs, "pour_id")))
    sr = "v_sample_results"
    p.add("cube_table", 20, 476, PAGE_W - 40, 234, table_visual([
        (col("cubes", "cube_id"), "Cube", 100, None), (col("cubes", "age_days"), "Age (days)", 70, None),
        (col("cubes", "cube_no"), "Cube no.", 64, None), (col("cubes", "test_date"), "Test date", 86, None),
        (col("cubes", "strength_mpa"), "Cube strength (MPa)", 120, "0.0"),
        (col(sr, "mean_mpa"), "Sample mean (MPa)", 120, "0.00"),
        (col(sr, "max_dev_pct"), "Max deviation (%)", 116, "0.0"), (col(sr, "status"), "Sample status", 100, None)],
        f"Cube results for the selected pour · {SIM}", sort=col("cubes", "cube_id")))
    return p


# --------------------------------------------------------------------------- theme and files
def theme() -> dict:
    greys = ["#605E5C", "#8A8886", "#C8C6C4"]
    return {
        "name": "ConcreteQC",
        "dataColors": [SUPPLIER_COLOURS[s] for s in SUPPLIERS] + greys,
        "background": "#FFFFFF", "foreground": INK, "tableAccent": "#F2C811",
        "good": STATUS["ACCEPT"][0], "neutral": STATUS["HOLD"][0], "bad": STATUS["INVESTIGATE"][0],
        "textClasses": {
            "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": INK_2},
            "title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": INK},
            "header": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": INK},
            "callout": {"fontFace": "Segoe UI Light", "fontSize": 22, "color": INK},
        },
        "visualStyles": {"*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}}],
            "border": [{"show": True, "color": {"solid": {"color": "#E1DFDD"}}, "radius": 0}],
            "padding": [{"top": 6, "bottom": 6, "left": 8, "right": 8}],
        }}, "page": {"*": {"background": [{"color": {"solid": {"color": "#F3F2F1"}}, "transparency": 0}]}}},
    }


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj if isinstance(obj, str) else json.dumps(obj, indent=2, ensure_ascii=False)
    path.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8", newline="\n")


def _platform(kind: str) -> dict:
    return {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": NAME},
            "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"concrete-qc/{kind}"))}}


def build(out_dir: Path = PBI_DIR, csv_dir: Path = config.POWERBI_DIR) -> Path:
    sm, rp = out_dir / f"{NAME}.SemanticModel", out_dir / f"{NAME}.Report"
    for d in (sm, rp):
        if d.exists():
            shutil.rmtree(d)
    _write(out_dir / f"{NAME}.pbip", {
        "$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})

    _write(sm / ".platform", _platform("SemanticModel"))
    _write(sm / "definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
                                     "version": "4.2", "settings": {}})
    _write(sm / "model.bim", model_bim(csv_dir))

    _write(rp / ".platform", _platform("Report"))
    _write(rp / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
                                    "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    d = rp / "definition"
    _write(d / "version.json", {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json",
                                "version": "2.0.0"})
    _write(rp / "StaticResources" / "RegisteredResources" / f"{NAME}.json", theme())
    _write(d / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/3.3.0/schema.json",
        "themeCollection": {"customTheme": {"name": f"{NAME}.json", "type": "RegisteredResources",
                                            "reportVersionAtImport": {"visual": "2.13.0", "report": "3.3.0", "page": "2.1.0"}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": f"{NAME}.json", "path": f"{NAME}.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True},
    })

    with (csv_dir / "mixes.csv").open(encoding="utf-8") as f:
        mixes = {r["grade"]: {k: float(v) for k, v in r.items() if k.endswith("_mpa")} for r in csv.DictReader(f)}
    pages = [overview(mixes), supplier_page(), drill_page()]
    _write(d / "pages" / "pages.json", {
        "$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    for p in pages:
        _write(d / "pages" / p.name / "page.json", {
            "$schema": f"{SCHEMA}/item/report/definition/page/2.1.0/schema.json",
            "name": p.name, "displayName": p.display, "displayOption": "FitToPage",
            "height": PAGE_H, "width": PAGE_W})
        for v in p.visuals:
            _write(d / "pages" / p.name / "visuals" / v["name"] / "visual.json", v)
    return out_dir / f"{NAME}.pbip"


def run() -> str:
    path = build()
    n = sum(1 for _ in (PBI_DIR / f"{NAME}.Report" / "definition" / "pages").rglob("visual.json"))
    msg = f"{path.name}: 3 pages, {n} visuals"
    print(msg)
    return msg


if __name__ == "__main__":
    run()
