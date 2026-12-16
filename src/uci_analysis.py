"""Clean the UCI concrete data and derive strength-gain behaviour (CLAUDE.md s.4).

Lab data only: used for 7/28-day strength gain, never as site results.
"""
import hashlib
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupShuffleSplit

import config

INGREDIENTS = [
    "cement_kg_m3", "slag_kg_m3", "flyash_kg_m3", "water_kg_m3",
    "superplasticizer_kg_m3", "coarse_agg_kg_m3", "fine_agg_kg_m3",
]
COLUMNS = INGREDIENTS + ["age_days", "strength_mpa"]
MIX_TYPES = ["OPC_only", "OPC+flyash", "OPC+slag", "OPC+slag+flyash"]

# Teal / rust / gold / slate (no blue or purple); marker shapes back up colour.
COLOURS = dict(zip(MIX_TYPES, ["#00a392", "#c4501c", "#c29200", "#374649"]))
SYMBOLS = dict(zip(MIX_TYPES, ["circle", "square", "diamond", "triangle-up"]))


def load_raw(path):
    """Read the raw file and rename by position. Returns (frame, original headers)."""
    raw = pd.read_csv(path)
    if raw.shape[1] != len(COLUMNS):
        raise ValueError(f"Expected {len(COLUMNS)} columns, found {raw.shape[1]}")
    headers = list(raw.columns)
    raw.columns = COLUMNS
    return raw, headers


def _mix_id(values):
    key = "|".join(f"{v:.{config.MIX_ID_DECIMALS}f}" for v in values)
    return "UCI-" + hashlib.sha1(key.encode()).hexdigest()[:10]


def clean(raw):
    """CLAUDE.md s.4.4 steps 1-5. Returns (one row per mix and age, log of counts)."""
    log = {"rows_loaded": len(raw), "columns": raw.shape[1]}
    non_numeric = [c for c in COLUMNS if not pd.api.types.is_numeric_dtype(raw[c])]
    if non_numeric:
        raise ValueError(f"Non-numeric columns: {non_numeric}")
    log["null_values"] = int(raw.isna().sum().sum())
    if log["null_values"]:
        raise ValueError("Nulls found in raw data; expected none")

    df = raw.drop_duplicates().copy()
    log["exact_duplicates_removed"] = len(raw) - len(df)

    df["mix_id"] = [_mix_id(v) for v in df[INGREDIENTS].to_numpy()]
    keys = ["mix_id", "age_days"]
    df = df.groupby(keys, as_index=False).agg(
        {**{c: "first" for c in INGREDIENTS}, "strength_mpa": ["mean", "size"]})
    df.columns = keys + INGREDIENTS + ["strength_mpa", "n_tests"]
    log["rows_merged_by_averaging"] = log["rows_loaded"] - log["exact_duplicates_removed"] - len(df)
    log["mix_age_pairs_averaged"] = int((df["n_tests"] > 1).sum())

    df["binder_kg_m3"] = df["cement_kg_m3"] + df["slag_kg_m3"] + df["flyash_kg_m3"]
    df["wb_ratio"] = df["water_kg_m3"] / df["binder_kg_m3"]
    df["scm_pct"] = (df["slag_kg_m3"] + df["flyash_kg_m3"]) / df["binder_kg_m3"] * 100
    slag, ash = df["slag_kg_m3"] > 0, df["flyash_kg_m3"] > 0
    df["mix_type"] = np.select(
        [slag & ash, slag, ash], ["OPC+slag+flyash", "OPC+slag", "OPC+flyash"], "OPC_only")

    checks = {
        "age": ~df["age_days"].between(*config.UCI_AGE_RANGE_DAYS),
        "strength": ~df["strength_mpa"].between(*config.UCI_STRENGTH_RANGE_MPA),
        "wb_ratio": ~df["wb_ratio"].between(*config.UCI_WB_RANGE),
    }
    for name, bad in checks.items():
        log[f"out_of_range_{name}"] = int(bad.sum())
    df["out_of_range"] = np.logical_or.reduce(list(checks.values()))
    log["rows_flagged_out_of_range"] = int(df["out_of_range"].sum())

    df = df.sort_values(keys).reset_index(drop=True)
    log["rows_kept"] = len(df)
    log["distinct_mixes"] = int(df["mix_id"].nunique())
    return df, log


def pair_ratios(df):
    """One row per mix that has both a 7-day and a 28-day result."""
    at = lambda age: df.loc[df["age_days"] == age, ["mix_id", "mix_type", "wb_ratio", "strength_mpa"]]
    out = at(7).merge(at(28)[["mix_id", "strength_mpa"]], on="mix_id", suffixes=("_7d", "_28d"))
    out = out.rename(columns={"strength_mpa_7d": "strength_7d_mpa", "strength_mpa_28d": "strength_28d_mpa"})
    out["ratio_7_28"] = out["strength_7d_mpa"] / out["strength_28d_mpa"]
    return out.sort_values("mix_id").reset_index(drop=True)


def ratio_table(ratios):
    groups = [("all mixes", ratios)] + [(t, ratios[ratios["mix_type"] == t]) for t in MIX_TYPES]
    rows = []
    for name, g in groups:
        r = g["ratio_7_28"]
        rows.append({"mix_type": name, "n": len(r), "mean": r.mean(), "median": r.median(),
                     "p10": r.quantile(0.10), "p90": r.quantile(0.90)})
    return pd.DataFrame(rows)


def choose_r7(ratios):
    opc = ratios.loc[ratios["mix_type"] == "OPC_only", "ratio_7_28"]
    enough = len(opc) >= config.MIN_OPC_PAIRS
    r = opc if enough else ratios["ratio_7_28"]
    return {"basis": "OPC_only" if enough else "all mixes", "n": len(r),
            "median": round(float(r.median()), 4), "p10": round(float(r.quantile(0.10)), 4)}


def write_r7(chosen):
    """Rewrite the generated block in config.py and update the loaded module."""
    path = config.ROOT / "config.py"
    block = (f"# BEGIN GENERATED (written by src/uci_analysis.py, do not edit by hand)\n"
             f"R7_MEDIAN = {chosen['median']}  # basis: {chosen['basis']}\n"
             f"R7_P10 = {chosen['p10']}\n"
             f"R7_N = {chosen['n']}\n"
             f"# END GENERATED")
    text = path.read_text(encoding="utf-8")
    new, count = re.subn(r"# BEGIN GENERATED.*?# END GENERATED", block, text, flags=re.S)
    if count != 1:
        raise ValueError("Generated block not found in config.py")
    if new != text:
        path.write_text(new, encoding="utf-8", newline="\n")
    config.R7_MEDIAN, config.R7_P10, config.R7_N = chosen["median"], chosen["p10"], chosen["n"]


def fit_models(df):
    """Log-age curve per mix type and gradient boosting, scored on held-out mixes."""
    split = GroupShuffleSplit(n_splits=1, test_size=config.TEST_SIZE, random_state=config.SEED)
    train_i, test_i = next(split.split(df, groups=df["mix_id"]))
    train, test = df.iloc[train_i], df.iloc[test_i]

    rows, curves, pooled = [], {}, []
    for t in MIX_TYPES:
        tr, te = train[train["mix_type"] == t], test[test["mix_type"] == t]
        a, b = np.polyfit(np.log(tr["age_days"]), tr["strength_mpa"], 1)
        curves[t] = (float(a), float(b))
        pred = a * np.log(te["age_days"]) + b
        pooled.append(pd.DataFrame({"y": te["strength_mpa"], "p": pred}))
        rows.append({"model": f"a*ln(age)+b, {t}", "a": a, "b": b, "n_train": len(tr),
                     "n_test": len(te), "r2": r2_score(te["strength_mpa"], pred),
                     "mae_mpa": mean_absolute_error(te["strength_mpa"], pred)})
    all_pred = pd.concat(pooled)
    rows.append({"model": "a*ln(age)+b, all types together", "n_train": len(train), "n_test": len(test),
                 "r2": r2_score(all_pred["y"], all_pred["p"]),
                 "mae_mpa": mean_absolute_error(all_pred["y"], all_pred["p"])})

    features = INGREDIENTS + ["age_days"]
    gbr = GradientBoostingRegressor(random_state=config.SEED).fit(train[features], train["strength_mpa"])
    pred = gbr.predict(test[features])
    rows.append({"model": "gradient boosting, 8 inputs", "n_train": len(train), "n_test": len(test),
                 "r2": r2_score(test["strength_mpa"], pred),
                 "mae_mpa": mean_absolute_error(test["strength_mpa"], pred)})
    return pd.DataFrame(rows), curves


def _style(fig, title, height):
    fig.update_layout(
        title=title, height=height, template="plotly_white",
        font=dict(family="Segoe UI, Arial, sans-serif", size=13, color="#252423"),
        margin=dict(l=70, r=30, t=90, b=60), legend=dict(orientation="h", y=1.06, x=0))
    fig.update_xaxes(gridcolor="#e6e6e6", zerolinecolor="#c8c6c4")
    fig.update_yaxes(gridcolor="#e6e6e6", zerolinecolor="#c8c6c4")


def chart_strength_age(df, curves):
    fig = go.Figure()
    for t in MIX_TYPES:
        g = df[df["mix_type"] == t]
        fig.add_scatter(x=g["age_days"], y=g["strength_mpa"], mode="markers", name=t,
                        legendgroup=t, marker=dict(color=COLOURS[t], symbol=SYMBOLS[t], size=7, opacity=0.5),
                        hovertemplate="age %{x} d<br>%{y:.1f} MPa<extra>" + t + "</extra>")
        a, b = curves[t]
        ages = np.geomspace(g["age_days"].min(), g["age_days"].max(), 60)
        fig.add_scatter(x=ages, y=a * np.log(ages) + b, mode="lines", legendgroup=t, showlegend=False,
                        line=dict(color=COLOURS[t], width=2.5), hoverinfo="skip")
    ticks = [1, 3, 7, 14, 28, 56, 90, 180, 365]
    fig.update_xaxes(type="log", title="Age (days, log scale)", tickvals=ticks, ticktext=ticks)
    fig.update_yaxes(title="Compressive strength (MPa)")
    _style(fig, "UCI lab data: strength vs age by mix type (lines: a·ln(age)+b on training mixes)", 560)
    return fig


def chart_ratios(ratios):
    """Small multiples: one histogram per mix type on a shared axis."""
    titles = [f"{t} (n = {int((ratios['mix_type'] == t).sum())})" for t in MIX_TYPES]
    fig = make_subplots(rows=len(MIX_TYPES), cols=1, shared_xaxes=True,
                        subplot_titles=titles, vertical_spacing=0.07)
    top = float(ratios["ratio_7_28"].max())
    for i, t in enumerate(MIX_TYPES, start=1):
        r = ratios.loc[ratios["mix_type"] == t, "ratio_7_28"]
        if r.empty:
            # An empty panel still needs a trace, or plotly stretches the shared axis.
            fig.add_scatter(x=[0.5], y=[0], mode="markers", marker=dict(opacity=0),
                            hoverinfo="skip", showlegend=False, row=i, col=1)
            fig.add_annotation(x=0.5, y=0.5, xref="x", yref=f"y{i if i > 1 else ''} domain",
                               text="No mix of this type was tested at both 7 and 28 days",
                               showarrow=False)
            fig.update_yaxes(showticklabels=False, zeroline=False, row=i, col=1)
            continue
        fig.add_histogram(x=r, xbins=dict(start=0, end=top + 0.05, size=0.05), row=i, col=1,
                          marker=dict(color=COLOURS[t], line=dict(color="white", width=2)),
                          hovertemplate="ratio %{x}<br>%{y} mixes<extra></extra>", showlegend=False)
        fig.add_vline(x=r.median(), line=dict(color="#252423", width=2, dash="dash"), row=i, col=1)
        fig.add_annotation(x=r.median(), y=1, yref=f"y{i if i > 1 else ''} domain", xref="x",
                           text=f"median {r.median():.2f}", showarrow=False, xanchor="left", xshift=4)
    fig.update_xaxes(range=[0, top + 0.1])
    fig.update_xaxes(title="7-day strength / 28-day strength", row=len(MIX_TYPES), col=1)
    fig.update_yaxes(title="Mixes")
    _style(fig, "UCI lab data: 7/28-day strength ratio by mix type", 760)
    return fig


def _markdown(table):
    def cell(v):
        if isinstance(v, str):
            return v
        if pd.isna(v):
            return "-"
        return str(int(v)) if float(v).is_integer() else f"{v:.3f}"
    lines = ["| " + " | ".join(table.columns) + " |", "|" + "---|" * len(table.columns)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in table.itertuples(index=False)]
    return "\n".join(lines)


def _other_mix_types(t):
    """Finding on the non-OPC types, worded from the numbers (t is indexed by mix_type)."""
    opc = t.loc["OPC_only", "median"]
    parts = []
    for m in MIX_TYPES[1:]:
        n = int(t.loc[m, "n"])
        if n == 0:
            parts.append(f"{m} has no mix tested at both 7 and 28 days, so no ratio can be stated")
            continue
        med = t.loc[m, "median"]
        side = "below" if med < opc else "above"
        parts.append(f"{m} has a median of {100 * med:.0f}% (n = {n}), {side} OPC-only")
    return "Other mix types: " + "; ".join(parts) + "."


def findings(df, ratios, table, scores, chosen):
    t = table.set_index("mix_type")
    pct = lambda name, col="median": f"{100 * t.loc[name, col]:.0f}%"
    gbr = scores.iloc[-1]
    curve = scores.iloc[-2]
    above_one = int((ratios["ratio_7_28"] > 1).sum())
    items = [
        f"OPC-only mixes reach a median {pct('OPC_only')} of 28-day strength at 7 days "
        f"(10th percentile {pct('OPC_only', 'p10')}, 90th {pct('OPC_only', 'p90')}, n = {int(t.loc['OPC_only', 'n'])}).",
        _other_mix_types(t),
        f"The simulation and the 7-day warning line use R7_MEDIAN = {chosen['median']} and "
        f"R7_P10 = {chosen['p10']} ({chosen['basis']}, n = {chosen['n']}). Both are my own rule, not IS values.",
        f"On mixes held out from training, gradient boosting on all 8 inputs scores R² = {gbr['r2']:.2f} "
        f"(MAE {gbr['mae_mpa']:.1f} MPa). Age alone (log curve per mix type) scores R² = {curve['r2']:.2f} "
        f"(MAE {curve['mae_mpa']:.1f} MPa), so mix proportions matter far more for prediction than age alone.",
        f"{len(ratios)} of {df['mix_id'].nunique()} mixes have both a 7-day and a 28-day result, "
        f"and {above_one} of them report a higher strength at 7 days than at 28.",
    ]
    return ("# UCI strength-age findings\n\n"
            "Laboratory data (Yeh, 1998). Used for strength-gain behaviour only, not as site results.\n\n"
            + "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))
            + "\n\n## 7/28-day ratio by mix type\n\n" + _markdown(table)
            + "\n\n## Model scores (20% of mixes held out)\n\n" + _markdown(scores) + "\n")


def run(verbose=True):
    raw, headers = load_raw(config.RAW_UCI_CSV)
    df, log = clean(raw)
    log["shape_as_expected"] = raw.shape == config.UCI_EXPECTED_SHAPE
    ratios = pair_ratios(df)
    table = ratio_table(ratios)
    chosen = choose_r7(ratios)
    write_r7(chosen)
    scores, curves = fit_models(df)

    for d in (config.PROCESSED_DIR, config.OUTPUT_DIR):
        d.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.PROCESSED_DIR / "uci_clean.csv", index=False, lineterminator="\n")
    ratios.to_csv(config.PROCESSED_DIR / "uci_ratios.csv", index=False, lineterminator="\n")

    lines = ["Original headers -> clean names:"]
    lines += [f"  {i}. {h} -> {c}" for i, (h, c) in enumerate(zip(headers, COLUMNS), 1)]
    lines += ["", "Cleaning log:"] + [f"  {k}: {v}" for k, v in log.items()]
    lines += ["", "Rows per mix_type:", df["mix_type"].value_counts().reindex(MIX_TYPES).to_string()]
    ages = df["age_days"].value_counts().sort_index()
    lines += ["", "Rows per age_days:"] + [f"  {a}: {n}" for a, n in ages.items()]
    report = "\n".join(lines) + "\n"
    (config.OUTPUT_DIR / "uci_cleaning_log.txt").write_text(report, encoding="utf-8", newline="\n")
    (config.OUTPUT_DIR / "uci_findings.md").write_text(
        findings(df, ratios, table, scores, chosen), encoding="utf-8", newline="\n")

    charts = {"uci_strength_vs_age": chart_strength_age(df, curves), "uci_ratio_hist": chart_ratios(ratios)}
    for name, fig in charts.items():
        # LF endings, so a fresh run on Windows matches the committed files
        (config.OUTPUT_DIR / f"{name}.html").write_text(
            fig.to_html(include_plotlyjs="directory", div_id=name), encoding="utf-8", newline="\n")

    if verbose:
        print(report)
        print(table.round(3).to_string(index=False), "\n")
        print("R7:", chosen, "\n")
        print(scores.round(3).to_string(index=False))
    return {"charts": charts}
