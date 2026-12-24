"""HTML preview of the Power BI report (CLAUDE.md s.8.3-8.4): outputs/dashboard.html.

It reads the exported CSV files, not the database, so it shows exactly what Power BI
would load. measures() mirrors the DAX in powerbi/MODEL.md.
"""
import html
import json

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

import config
from src import export_powerbi

SIM = "SIMULATED SITE DATA"
INK, INK_2, GRID, AXIS = "#252423", "#605e5c", "#e6e6e6", "#c8c6c4"
# Categorical slots for the three suppliers, the same hues as the UCI charts.
# Validated as a set (dataviz validate_palette.js, light, all pairs): CVD dE 11.0,
# normal-vision dE 15.8. C is below 3:1 on white, so every chart has a data table.
SUPPLIER_COLOURS = {"A": "#00a392", "B": "#c4501c", "C": "#c29200"}
SUPPLIER_SYMBOLS = {"A": "circle", "B": "square", "C": "diamond"}
# Status colours are reserved for status, and always shown with a label and a mark.
STATUS = {
    "ACCEPT": ("#0aac23", "#e3f5e6", "✓", "Accept"),
    "HOLD": ("#fbb315", "#fff4d6", "⏸", "Hold"),
    "INVESTIGATE": ("#dc3c3d", "#fbe3e3", "!", "Investigate"),
    "PENDING_28D": ("#8a8886", "#f0efee", "…", "Pending 28-day"),
}
STATUS_ORDER = ["INVESTIGATE", "HOLD", "PENDING_28D", "ACCEPT"]   # worst first
ELEMENTS = {"column_wall": "Columns and shear walls", "slab_beam": "Slabs and beams",
            "basement_wall": "Basement walls", "raft": "Raft"}
GRADES = ["M30", "M35", "M40"]


def floor_name(floor):
    if floor == config.RAFT_FLOOR:
        return "Raft"
    if floor == config.BASEMENT_FLOOR:
        return "B1"
    return "G" if floor == 0 else str(floor)


# --- measures (same definitions as the DAX in powerbi/MODEL.md) ---

def _valid_28(frames):
    r = frames["v_sample_results"]
    return r[(r["age_days"] == config.ACCEPT_AGE_DAYS) & (r["status"] == "VALID")]


def measures(frames):
    results = frames["v_sample_results"]
    pours = frames["v_pour_status"]
    verdicts = frames["v_sample_verdicts"]["verdict"]
    valid = _valid_28(frames).merge(frames["mixes"][["mix_id", "target_mean_mpa"]], on="mix_id")
    volume = pours.groupby("supplier_id")["volume_m3"].sum()
    judged = verdicts.isin(["PASS", "FAIL"]).sum()
    return {
        "pours": len(pours),
        "pass_rate_pct": 100 * (verdicts == "PASS").sum() / judged if judged else float("nan"),
        "below_fck": int((valid["mean_mpa"] < valid["fck_mpa"]).sum()),
        "invalid_samples": int((results["status"] == "INVALID").sum()),
        "pours_on_hold": int((pours["status"] == "HOLD").sum()),
        "pours_to_investigate": int((pours["status"] == "INVESTIGATE").sum()),
        "avg_vs_target_mpa": float((valid["mean_mpa"] - valid["target_mean_mpa"]).mean()),
        "warnings_7d": int(frames["v_7day_warning"]["is_warning"].sum()),
        "supplier_share_pct": (100 * volume / volume.sum()).to_dict(),
    }


# --- charts ---

def _style(fig, title, height):
    fig.update_layout(
        # Title and legend sit in the top margin, above the first panel's title.
        title=dict(text=title, x=0, xanchor="left", yref="container", y=1, yanchor="top",
                   pad=dict(t=14), font=dict(size=15)),
        height=height, template="plotly_white", hovermode="closest",
        font=dict(family="Segoe UI, Arial, sans-serif", size=13, color=INK),
        margin=dict(l=70, r=150, t=110, b=50),
        legend=dict(orientation="h", yref="container", y=1 - 46 / height, yanchor="top",
                    x=0, title=None),
        hoverlabel=dict(bgcolor="white", font=dict(color=INK)))
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS)
    for a in fig.layout.annotations:          # subplot titles: left, secondary ink
        if a.text and a.text.startswith("<b>"):
            a.update(x=0, xanchor="left", font=dict(size=13, color=INK_2))
    return fig


def _hline(fig, y, text, row, dash, colour=INK_2):
    fig.add_hline(y=y, row=row, col=1, line=dict(color=colour, width=1.5, dash=dash),
                  annotation=dict(text=text, xanchor="left", x=1.005, xref="paper",
                                  font=dict(size=12, color=INK_2), showarrow=False))


def chart_strength(frames):
    valid = _valid_28(frames).merge(frames["mixes"][["mix_id", "target_mean_mpa"]], on="mix_id")
    fig = make_subplots(rows=len(GRADES), cols=1, shared_xaxes=True, vertical_spacing=0.07,
                        subplot_titles=[f"<b>{g}</b>" for g in GRADES])
    for row, grade in enumerate(GRADES, 1):
        g = valid[valid["grade"] == grade]
        for sup, colour in SUPPLIER_COLOURS.items():
            s = g[g["supplier_id"] == sup]
            fig.add_trace(go.Scatter(
                x=s["test_date"], y=s["mean_mpa"], mode="markers", name=f"Supplier {sup}",
                legendgroup=sup, showlegend=row == 1,
                marker=dict(color=colour, symbol=SUPPLIER_SYMBOLS[sup], size=8,
                            line=dict(color="white", width=1.5)),
                customdata=s[["pour_id", "sample_id", "element"]],
                hovertemplate=("%{customdata[0]} %{customdata[1]}<br>%{customdata[2]}<br>"
                               "tested %{x}<br><b>%{y:.1f} MPa</b><extra>Supplier " + sup + "</extra>")),
                row=row, col=1)
        mix = frames["mixes"].set_index("grade").loc[grade]
        fck, target = mix["fck_mpa"], mix["target_mean_mpa"]
        _hline(fig, target, f"target {target:g}", row, "dash")
        _hline(fig, fck, f"fck {fck:g}", row, "solid")
        _hline(fig, fck - config.TABLE11_INDIVIDUAL_MARGIN_MPA,
               f"fck − {config.TABLE11_INDIVIDUAL_MARGIN_MPA:g}", row, "dot")
        fig.update_yaxes(title_text="MPa", row=row, col=1)
    table = valid[["test_date", "grade", "supplier_id", "pour_id", "sample_id", "mean_mpa",
                   "fck_mpa", "target_mean_mpa"]].sort_values(["grade", "test_date"])
    return _style(fig, f"Valid 28-day results against fck and target mean, by grade · {SIM}", 760), table


def chart_cusum(frames):
    cus = frames["supplier_cusum"]
    sups = list(SUPPLIER_COLOURS)
    fig = make_subplots(rows=len(sups), cols=1, shared_xaxes=True, vertical_spacing=0.07,
                        subplot_titles=[f"<b>Supplier {s}</b>" for s in sups])
    bases = {"28D": ("solid", "28-day results"), "7D_PREDICTED": ("dot", "7-day predicted (early watch, own rule)")}
    for row, sup in enumerate(sups, 1):
        for basis, (dash, label) in bases.items():
            d = cus[(cus["supplier_id"] == sup) & (cus["basis"] == basis)]
            fig.add_trace(go.Scatter(
                x=d["test_date"], y=d["cusum"], mode="lines", name=label, legendgroup=basis,
                showlegend=row == 1, line_shape="hv",   # the sum changes only when a result arrives
                opacity=1 if basis == "28D" else 0.55,
                line=dict(color=SUPPLIER_COLOURS[sup], width=2 if basis == "28D" else 1.5, dash=dash),
                customdata=d[["pour_id", "z"]],
                hovertemplate="%{x}<br>%{customdata[0]}, z = %{customdata[1]:.2f}<br>"
                              "<b>CUSUM %{y:.2f}</b><extra>" + sup + " " + basis + "</extra>"),
                row=row, col=1)
            hit = d[d["is_signal"] == 1]
            if len(hit):
                first = hit.iloc[0]
                fig.add_annotation(x=first["test_date"], y=first["cusum"], row=row, col=1,
                                   text=f"{'28-day' if basis == '28D' else '7-day'} signal {first['test_date']}",
                                   showarrow=True, arrowhead=0, ax=0, ay=-34 if basis == "28D" else 34,
                                   font=dict(size=11, color=INK), bgcolor="white")
        _hline(fig, config.CUSUM_H, f"decision line h = {config.CUSUM_H:g}", row, "dash", STATUS["INVESTIGATE"][0])
        fig.update_yaxes(title_text="C⁻", row=row, col=1)
    table = cus[["supplier_id", "basis", "seq", "test_date", "pour_id", "z", "cusum", "is_signal"]]
    return _style(fig, f"Lower CUSUM per supplier (k = {config.CUSUM_K:g}) · {SIM}", 720), table


def chart_monthly(frames):
    m = frames["v_supplier_monthly"]
    panels = [("mean_minus_target_mpa", "Mean minus target mean (MPa)"),
              ("sd_of_margin_mpa", "Standard deviation (MPa)"),
              ("pct_below_fck", "Results below fck (%)")]
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        subplot_titles=[f"<b>{t}</b>" for _, t in panels])
    for row, (col, title) in enumerate(panels, 1):
        for sup, colour in SUPPLIER_COLOURS.items():
            d = m[m["supplier_id"] == sup]
            fig.add_trace(go.Scatter(
                x=d["month"], y=d[col], mode="lines+markers", name=f"Supplier {sup}",
                legendgroup=sup, showlegend=row == 1,
                line=dict(color=colour, width=2),
                marker=dict(color=colour, symbol=SUPPLIER_SYMBOLS[sup], size=8, line=dict(color="white", width=1.5)),
                customdata=d[["n_results"]],
                hovertemplate="%{x}<br><b>%{y:.2f}</b><br>n = %{customdata[0]}<extra>Supplier " + sup + "</extra>"),
                row=row, col=1)
        if row == 1:
            _hline(fig, 0, "on target", row, "solid")
    fig.update_xaxes(type="category", categoryorder="category ascending")
    table = m[["supplier_id", "month", "n_results", "mean_mpa", "mean_minus_target_mpa",
               "sd_of_margin_mpa", "pct_below_fck"]]
    return _style(fig, f"Monthly 28-day results per supplier · {SIM}", 720), table


# --- HTML pieces ---

def _esc(value):
    return html.escape("" if pd.isna(value) else str(value))


def _chip(status, text=None):
    bar, bg, mark, label = STATUS[status]
    return (f'<span class="chip" style="background:{bg};border-left-color:{bar}">'
            f'<span aria-hidden="true">{mark}</span> {_esc(text or label)}</span>')


def _table(frame, cls="data"):
    return frame.to_html(index=False, classes=cls, border=0, na_rep="", float_format=lambda v: f"{v:.2f}")


def _figure(fig, table, div_id):
    body = fig.to_html(full_html=False, include_plotlyjs=False, div_id=div_id,
                       config={"displaylogo": False, "responsive": True})
    return (f'<div class="card">{body}<details><summary>Data table ({len(table)} rows)</summary>'
            f'<div class="scroll">{_table(table)}</div></details></div>')


def _kpis(m):
    tiles = [
        ("Pours", f"{m['pours']}", "", None),
        ("Pass rate, 28-day", f"{m['pass_rate_pct']:.1f}%", "Table 11 verdicts, pending left out", None),
        ("Results below fck", f"{m['below_fck']}", "valid 28-day results", None),
        ("Avg strength vs target", f"{m['avg_vs_target_mpa']:+.2f} MPa", "valid 28-day results", None),
        ("Pours on hold", f"{m['pours_on_hold']}", "", "HOLD"),
        ("Pours to investigate", f"{m['pours_to_investigate']}", "", "INVESTIGATE"),
        ("Invalid samples", f"{m['invalid_samples']}", "a cube > 15% from its sample mean", None),
        ("7-day warnings", f"{m['warnings_7d']}", "samples, early warning (own rule)", None),
    ]
    out = []
    for label, value, note, status in tiles:
        edge = f' style="border-top-color:{STATUS[status][0]}"' if status else ""
        out.append(f'<div class="kpi"{edge}><div class="kpi-label">{label}</div>'
                   f'<div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div>')
    return '<div class="kpis">' + "".join(out) + "</div>"


def _matrix(frames):
    p = frames["v_pour_status"]
    head = "".join(f"<th>{ELEMENTS[e]}</th>" for e in ELEMENTS)
    rows = []
    for floor in sorted(p["floor"].unique(), reverse=True):     # top floor at the top, like the tower
        cells = []
        for element in ELEMENTS:
            here = p[(p["floor"] == floor) & (p["element"] == element)].sort_values("cast_date")
            chips = "".join(
                f'<a href="#pour-{_esc(r.pour_id)}" class="cell-link" data-pour="{_esc(r.pour_id)}" '
                f'title="{_esc(r.pour_id)} · {_esc(r.status)} · {_esc(r.reason_codes)}">'
                f'{_chip(r.status, f"{r.pour_id} {STATUS[r.status][3]}")}</a>'
                for r in here.itertuples())
            cells.append(f"<td>{chips}</td>")
        rows.append(f'<tr><th scope="row">{floor_name(floor)}</th>{"".join(cells)}</tr>')
    counts = p["status"].value_counts()
    legend = " ".join(_chip(s, f"{STATUS[s][3]}: {counts.get(s, 0)}") for s in STATUS_ORDER)
    return (f'<div class="card"><h3>Pour status by floor · {SIM}</h3><p class="legend">{legend}</p>'
            f'<div class="scroll matrix-wrap"><table class="matrix"><thead><tr><th>Floor</th>{head}</tr>'
            f'</thead><tbody>{"".join(rows)}</tbody></table></div></div>')


def _supplier_summary(frames, m):
    cus = frames["supplier_cusum"]
    rows = []
    for sup in SUPPLIER_COLOURS:
        name = frames["suppliers"].set_index("supplier_id").loc[sup, "name"]
        firsts = []
        for basis, label in (("28D", "28-day"), ("7D_PREDICTED", "7-day predicted")):
            hit = cus[(cus["supplier_id"] == sup) & (cus["basis"] == basis) & (cus["is_signal"] == 1)]
            firsts.append(hit["test_date"].min() if len(hit) else "none")
        pours = frames["v_pour_status"]
        n = int((pours["supplier_id"] == sup).sum())
        rows.append(f'<tr><td><span class="swatch" style="background:{SUPPLIER_COLOURS[sup]}"></span>'
                    f'{_esc(sup)} · {_esc(name)}</td><td class="num">{n}</td>'
                    f'<td class="num">{m["supplier_share_pct"].get(sup, 0):.1f}%</td>'
                    f'<td>{firsts[0]}</td><td>{firsts[1]}</td></tr>')
    return ('<div class="card"><h3>Suppliers · ' + SIM + '</h3><table class="data"><thead><tr>'
            '<th>Supplier</th><th>Pours</th><th>Share of volume</th><th>First 28-day CUSUM signal</th>'
            '<th>First 7-day predicted signal</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table>'
            '<p class="note">A CUSUM signal is a reason to look at the supplier, not proof of a fault. '
            'The 7-day predicted line is noisier: see outputs/seed_study.md.</p></div>')


def _drill_data(frames):
    pours = frames["v_pour_status"].sort_values("cast_date")
    pours = pours.assign(floor_name=pours["floor"].map(floor_name), element_name=pours["element"].map(ELEMENTS))
    cubes = frames["cubes"].merge(
        frames["v_sample_results"][["result_key", "pour_id", "mean_mpa", "max_dev_pct", "status", "fck_mpa"]],
        on="result_key").sort_values(["pour_id", "sample_id", "age_days", "cube_no"])
    keep_p = ["pour_id", "cast_date", "floor_name", "element_name", "mix_id", "supplier_id", "volume_m3",
              "status", "reason_codes", "recommended_action", "n_pass", "n_fail", "n_pending"]
    keep_c = ["pour_id", "sample_id", "age_days", "cube_no", "test_date", "strength_mpa",
              "mean_mpa", "max_dev_pct", "status", "fck_mpa"]
    clean = lambda f: json.loads(f.to_json(orient="records"))
    return {"pours": clean(pours[keep_p]), "cubes": clean(cubes[keep_c]),
            "status": {k: list(v) for k, v in STATUS.items()}}


CSS = """
:root { --ink:#252423; --ink-2:#605e5c; --line:#e1dfdd; --bg:#f3f2f1; --card:#ffffff; --accent:#f2c811; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:14px/1.45 "Segoe UI", Arial, sans-serif; }
header { background:#252423; color:#fff; padding:14px 28px; position:sticky; top:0; z-index:5;
         display:flex; gap:28px; align-items:center; flex-wrap:wrap; border-bottom:3px solid var(--accent); }
header h1 { font-size:17px; font-weight:600; margin:0; }
header .sim { font-size:12px; background:var(--accent); color:#252423; padding:2px 8px; font-weight:600; }
nav a { color:#fff; text-decoration:none; margin-right:18px; padding:4px 0; border-bottom:2px solid transparent; }
nav a:hover, nav a:focus { border-bottom-color:var(--accent); outline:none; }
main { padding:20px 28px 60px; max-width:1500px; margin:0 auto; }
section { margin-bottom:36px; scroll-margin-top:70px; }
h2 { font-size:20px; font-weight:600; margin:8px 0 4px; }
h3 { font-size:15px; font-weight:600; margin:0 0 8px; }
.lead { color:var(--ink-2); margin:0 0 16px; max-width:900px; }
.card { background:var(--card); border:1px solid var(--line); padding:16px; margin-bottom:16px; }
.kpis { display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; margin-bottom:16px; }
.kpi { background:var(--card); border:1px solid var(--line); border-top:3px solid var(--ink-2); padding:12px 14px; }
.kpi-label { color:var(--ink-2); font-size:12.5px; }
.kpi-value { font-size:26px; font-weight:600; font-variant-numeric:tabular-nums; margin:2px 0; }
.kpi-note { color:var(--ink-2); font-size:11.5px; min-height:16px; }
.chip { display:inline-block; border-left:4px solid; padding:1px 7px; margin:2px 4px 2px 0; font-size:12px;
        color:var(--ink); white-space:nowrap; }
.legend .chip { font-size:12.5px; }
.cell-link { text-decoration:none; }
.cell-link:hover .chip, .cell-link:focus .chip { outline:1px solid var(--ink); }
table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
th, td { text-align:left; padding:5px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
thead th { position:sticky; top:0; background:#faf9f8; font-weight:600; font-size:12.5px; color:var(--ink-2); }
td.num, th.num { text-align:right; }
.matrix { table-layout:fixed; min-width:760px; }
.matrix th:first-child { width:70px; }
.matrix th[scope=row] { color:var(--ink-2); font-weight:600; }
.scroll { max-height:420px; overflow:auto; }
.matrix-wrap { max-height:none; }
details { margin-top:8px; }
summary { cursor:pointer; color:var(--ink-2); font-size:13px; }
table.data { font-size:12.5px; }
.swatch { display:inline-block; width:10px; height:10px; margin-right:8px; }
.note { color:var(--ink-2); font-size:12.5px; margin:8px 0 0; }
.filters { display:flex; gap:16px; flex-wrap:wrap; margin-bottom:10px; align-items:end; }
.filters label { font-size:12px; color:var(--ink-2); display:flex; flex-direction:column; gap:3px; }
select { font:inherit; padding:4px 6px; border:1px solid #8a8886; background:#fff; min-width:140px; }
#pour-table tbody tr { cursor:pointer; }
#pour-table tbody tr:hover { background:#faf9f8; }
#pour-table tbody tr.selected { background:#fff8d6; }
#pour-table td:nth-child(2) { white-space:nowrap; }
#pour-table td.action { max-width:420px; font-size:12px; color:var(--ink-2); }
#cube-panel .empty { color:var(--ink-2); }
footer { color:var(--ink-2); font-size:12px; padding:0 28px 30px; max-width:1500px; margin:0 auto; }
@media (max-width:700px) { header { position:static; padding:12px 16px; gap:10px; } main { padding:16px 12px 40px; }
  .kpis { grid-template-columns:repeat(2, 1fr); } .card { padding:12px; overflow-x:auto; }
  .js-plotly-plot { min-width:760px; } .matrix { min-width:640px; } .matrix th:first-child { width:48px; } footer { padding:0 12px 24px; } }
"""

JS = """
const D = JSON.parse(document.getElementById('drill-data').textContent);
const $ = (s) => document.querySelector(s);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
function chip(status, text) {
  const [bar, bg, mark, label] = D.status[status];
  const s = el('span', null, 'chip'); s.style.background = bg; s.style.borderLeftColor = bar;
  const m = el('span', mark); m.setAttribute('aria-hidden', 'true'); s.append(m, ' ' + (text || label)); return s;
}
function fill(id, values) {
  const sel = $(id); [...new Set(values)].sort().forEach(v => sel.append(new Option(v, v)));
}
fill('#f-status', D.pours.map(p => p.status));
fill('#f-supplier', D.pours.map(p => p.supplier_id));
fill('#f-grade', D.pours.map(p => p.mix_id));
const fmt = (v, d) => (v === null || v === undefined) ? '' : (typeof v === 'number' ? v.toFixed(d) : v);
function showCubes(pourId) {
  const panel = $('#cube-panel'); panel.replaceChildren();
  document.querySelectorAll('#pour-table tbody tr').forEach(r => r.classList.toggle('selected', r.dataset.pour === pourId));
  const pour = D.pours.find(p => p.pour_id === pourId);
  if (!pour) { panel.append(el('p', 'Select a pour in the table above to see its cubes.', 'empty')); return; }
  const h = el('h3', 'Cubes of ' + pourId + ' \\u00b7 SIMULATED SITE DATA'); panel.append(h);
  const p = el('p'); p.append(chip(pour.status), ' ' + pour.mix_id + ', supplier ' + pour.supplier_id + ', ' +
    pour.element_name + ', floor ' + pour.floor_name + ', cast ' + pour.cast_date + ', ' + pour.volume_m3 + ' m\\u00b3'); panel.append(p);
  if (pour.recommended_action) panel.append(el('p', 'Recommended action: ' + pour.recommended_action, 'note'));
  const rows = D.cubes.filter(c => c.pour_id === pourId);
  if (!rows.length) { panel.append(el('p', 'No cube has been tested yet.', 'empty')); return; }
  const t = el('table', null, 'data'); const head = el('tr');
  ['Sample', 'Age (days)', 'Cube', 'Tested', 'Cube MPa', 'Sample mean MPa', 'Max deviation %', 'Sample status', 'fck MPa']
    .forEach((c, i) => { const th = el('th', c); if (i > 0 && i !== 3 && i !== 7) th.className = 'num'; head.append(th); });
  t.append(el('thead')); t.tHead.append(head); const body = el('tbody');
  rows.forEach(c => { const tr = el('tr');
    [[c.sample_id], [c.age_days, 0, 1], [c.cube_no, 0, 1], [c.test_date], [c.strength_mpa, 1, 1],
     [c.mean_mpa, 2, 1], [c.max_dev_pct, 1, 1], [c.status], [c.fck_mpa, 0, 1]]
      .forEach(([v, d, n]) => tr.append(el('td', fmt(v, d), n ? 'num' : undefined)));
    body.append(tr); });
  t.append(body); panel.append(t);
}
function render() {
  const fs = $('#f-status').value, fsup = $('#f-supplier').value, fg = $('#f-grade').value;
  const body = $('#pour-table tbody'); body.replaceChildren(); let n = 0;
  D.pours.filter(p => (!fs || p.status === fs) && (!fsup || p.supplier_id === fsup) && (!fg || p.mix_id === fg))
    .forEach(p => { n++; const tr = el('tr'); tr.dataset.pour = p.pour_id; tr.id = 'pour-' + p.pour_id; tr.tabIndex = 0;
      const st = el('td'); st.append(chip(p.status));
      tr.append(el('td', p.pour_id), el('td', p.cast_date), el('td', p.floor_name), el('td', p.element_name),
        el('td', p.mix_id), el('td', p.supplier_id), el('td', fmt(p.volume_m3, 0), 'num'), st,
        el('td', (p.reason_codes || '').replaceAll(',', ', ')), el('td', p.recommended_action || '', 'action'));
      tr.addEventListener('click', () => showCubes(p.pour_id));
      tr.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showCubes(p.pour_id); } });
      body.append(tr); });
  $('#pour-count').textContent = n + ' of ' + D.pours.length + ' pours';
}
['#f-status', '#f-supplier', '#f-grade'].forEach(id => $(id).addEventListener('change', render));
render(); showCubes(null);
document.querySelectorAll('.cell-link').forEach(a => a.addEventListener('click', e => {
  ['#f-status', '#f-supplier', '#f-grade'].forEach(id => $(id).value = ''); render();
  showCubes(a.dataset.pour);
}));
"""


def build_html(frames):
    """Return (html text, list of figures)."""
    m = measures(frames)
    (f1, t1), (f2, t2), (f3, t3) = chart_strength(frames), chart_cusum(frames), chart_monthly(frames)
    as_of = frames["calendar"]["date"].max()
    last_test = frames["cubes"]["test_date"].max()
    drill = json.dumps(_drill_data(frames)).replace("</", "<\\/")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Concrete QC tracker: preview ({SIM})</title>
<style>{CSS}</style>
<script src="plotly.min.js"></script>
</head><body>
<header><h1>Concrete QC &amp; IS 456 compliance: G+22 tower</h1><span class="sim">{SIM}</span>
<nav aria-label="Pages"><a href="#overview">1 Overview</a><a href="#suppliers">2 Supplier quality</a>
<a href="#pours">3 Pour drill-down</a></nav></header>
<main>
<section id="overview" aria-labelledby="h-overview">
<h2 id="h-overview">1. Overview</h2>
<p class="lead">Every pour of a simulated G+22 residential tower, checked against IS 456 (sampling Cl. 15.2.2,
validity Cl. 15.4, acceptance Cl. 16.1 Table 11) and my own 7-day early-warning rule. Results tested up to {last_test}.
Click a pour in the floor matrix to see its cubes.</p>
{_kpis(m)}
{_matrix(frames)}
{_figure(f1, t1, "strength-trend")}
</section>
<section id="suppliers" aria-labelledby="h-suppliers">
<h2 id="h-suppliers">2. Supplier quality</h2>
<p class="lead">The lower CUSUM adds up how far each supplier's results fall below the target mean
(z = (x − target) / s). Crossing the decision line h means the supplier has been weak for long enough to act on.
k and h are my own choices (NIST/SEMATECH e-Handbook 6.3.2.3.1).</p>
{_supplier_summary(frames, m)}
{_figure(f2, t2, "cusum")}
{_figure(f3, t3, "monthly")}
</section>
<section id="pours" aria-labelledby="h-pours">
<h2 id="h-pours">3. Pour drill-down</h2>
<p class="lead">Status, the reasons behind it and the recommended action for every pour. Select a pour to see its cubes.</p>
<div class="card"><h3>Pours · {SIM}</h3>
<div class="filters"><label>Status<select id="f-status"><option value="">All</option></select></label>
<label>Supplier<select id="f-supplier"><option value="">All</option></select></label>
<label>Grade<select id="f-grade"><option value="">All</option></select></label>
<span id="pour-count" class="note" aria-live="polite"></span></div>
<div class="scroll"><table id="pour-table" class="data"><thead><tr><th>Pour</th><th>Cast</th><th>Floor</th>
<th>Element</th><th>Grade</th><th>Supplier</th><th class="num">m³</th><th>Status</th><th>Reasons</th>
<th>Recommended action</th></tr></thead><tbody></tbody></table></div></div>
<div class="card" id="cube-panel"></div>
</section>
</main>
<footer>Site data is simulated (seed {config.SEED}); nothing here describes a real site or supplier.
Table 11 values follow IS 456 as amended. The tracker supports decisions; it does not replace the
engineer-in-charge or the PMC. Calendar runs to {as_of}.</footer>
<script type="application/json" id="drill-data">{drill}</script>
<script>{JS}</script>
</body></html>
"""
    return page, [f1, f2, f3]


def write(frames, path=None):
    path = config.OUTPUT_DIR / "dashboard.html" if path is None else path
    page, figures = build_html(frames)
    path.write_text(page, encoding="utf-8", newline="\n")
    js = path.parent / "plotly.min.js"
    if not js.exists():
        js.write_text(get_plotlyjs(), encoding="utf-8")
    return figures


def run():
    frames = export_powerbi.load()
    write(frames)
    m = measures(frames)
    print(f"dashboard.html: {m['pours']} pours, hold {m['pours_on_hold']}, "
          f"investigate {m['pours_to_investigate']}, pass rate {m['pass_rate_pct']:.1f}%")
