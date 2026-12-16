"""Validation of the flags against the answer key (CLAUDE.md s.6.4 and s.9).

Nothing here reads the SQL checks to decide what is right. Every flag is worked
out again from the raw tables with rules.py. A second, clean data set (same random
draws, no planted weak strengths) then tells planted flags from chance ones.
"""
import pandas as pd

import config
from src import build_db, cusum, rules, simulate_site

ORDER = ["test_date", "arrival_time", "sample_id"]


def sample_table(data):
    """One row per sample and tested age, with pour, mix and truck details."""
    cubes = (data["cubes"].groupby(["sample_id", "age_days"])
             .agg(cubes=("strength_mpa", list), test_date=("test_date", "min")).reset_index())
    out = (cubes.merge(data["samples"], on="sample_id")
           .merge(data["pours"], on="pour_id")
           .merge(data["mixes"], on="mix_id")
           .merge(data["deliveries"][["truck_id", "arrival_time"]], on="truck_id"))
    result = [rules.sample_result(c) for c in out["cubes"]]
    out["mean_mpa"] = [r["mean_mpa"] for r in result]
    out["status"] = [r["status"] for r in result]
    return out.sort_values(["age_days", *ORDER]).reset_index(drop=True)


def table11(samples):
    """Every Table 11 group of every grade, with the SD known when it closed."""
    final = samples[(samples["age_days"] == config.ACCEPT_AGE_DAYS) & (samples["status"] == "VALID")]
    size = config.TABLE11_GROUP_SIZE
    out = []
    for grade, g in final.sort_values(ORDER).groupby("grade"):
        fck, results = int(g["fck_mpa"].iloc[0]), list(g["mean_mpa"])
        for start in range(0, len(results), size):
            rows = g.iloc[start:start + size]
            sd, _ = rules.sd_used(fck, results[:start + len(rows)])
            group, = rules.table11_groups(results[start:start + size], fck, sd)
            out.append({**group, "grade": grade, "rows": rows})
    return out


def rule_flags(data):
    """{(pour_id, reason)} worked out from the raw tables."""
    samples = sample_table(data)
    pours, trucks = data["pours"], data["deliveries"]
    early = samples[samples["age_days"] == config.EARLY_AGE_DAYS]
    final = samples[samples["age_days"] == config.ACCEPT_AGE_DAYS]
    flags = {(r.pour_id, "EARLY_WARNING_7D") for r in early.itertuples()
             if rules.early_warning(r.mean_mpa, r.fck_mpa)}
    flags |= {(r.pour_id, f"{r.status}_SAMPLE") for r in final.itertuples() if r.status != "VALID"}
    flags |= {(r.pour_id, "SLUMP_PLACED") for r in trucks.itertuples()
              if rules.slump_status(r.slump_mm, config.SLUMP_MIN_MM, config.SLUMP_MAX_MM, r.placed) == "HOLD"}
    taken = data["samples"]["pour_id"].value_counts()
    flags |= {(r.pour_id, "UNDER_SAMPLED") for r in pours.itertuples()
              if taken.get(r.pour_id, 0) < rules.required_samples(r.volume_m3)}

    grade_of = pours.merge(data["mixes"][["mix_id", "grade"]], on="mix_id")[["pour_id", "grade"]]
    deliveries = trucks.merge(grade_of, on="pour_id").to_dict("records")
    for group in table11(samples):
        rows = group["rows"]
        flags |= {(p, "INDIVIDUAL_FAIL")
                  for p, ok in zip(rows["pour_id"], group["individual_ok"]) if not ok}
        if group["mean_ok"] is False:
            hit = rules.affected_concrete(deliveries, list(rows["truck_id"]))
            flags |= {(p, "GROUP_MEAN_FAIL") for p in hit["pour_ids"]}
    return flags


def view_flags(con):
    rows = con.execute("SELECT pour_id, reason FROM v_pour_reasons").fetchall()
    return {(p, r) for p, r in rows if r not in rules.INFO_REASONS}


def cusum_frame(samples):
    """The same two CUSUM series as the table supplier_cusum, from the raw tables."""
    out = []
    for basis in cusum.BASES:
        age, share = cusum.source(basis)
        rows = samples[(samples["age_days"] == age) & (samples["status"] == "VALID")]
        for supplier, g in rows.sort_values(ORDER).groupby("supplier_id"):
            z = (g["mean_mpa"] / share - g["target_mean_mpa"]) / g["assumed_sd_mpa"]
            total = cusum.lower_cusum(z)
            out.append(g[["supplier_id", "sample_id", "pour_id", "test_date"]].assign(
                basis=basis, seq=range(1, len(g) + 1), cusum=total,
                is_signal=[c < config.CUSUM_H for c in total]))
    return pd.concat(out, ignore_index=True)


def drift_timing(data):
    """When the planted drift became visible to each method (None: never).

    A CUSUM detection is a signal on a result from a drifted pour. A signal on an
    older result is a false alarm, not an early success.
    """
    samples = sample_table(data)
    key = data["planted"].set_index("type")
    drifted = set(key.loc["SUPPLIER_DRIFT", "pour_id"].split(";"))
    series = cusum_frame(samples)
    out = {}
    for basis in cusum.BASES:
        hit = series[(series["basis"] == basis) & series["is_signal"] & series["pour_id"].isin(drifted)
                     & (series["supplier_id"] == config.DRIFT_SUPPLIER)]
        out[basis] = None if hit.empty else hit["test_date"].min()
    failed = [g["rows"]["test_date"].max() for g in table11(samples)
              if g["status"] == "FAIL" and drifted & set(g["rows"]["pour_id"])]
    out["TABLE11"] = min(failed, default=None)
    return out


def _issues(data, flags):
    """One row per planted problem: was every expected flag raised?"""
    samples = sample_table(data)
    groups = table11(samples)
    timing = drift_timing(data)
    expected = {"BAD_BATCH": ["EARLY_WARNING_7D", "INDIVIDUAL_FAIL"], "SLUMP_OUT_OF_RANGE": ["SLUMP_PLACED"],
                "INVALID_SAMPLE": ["INVALID_SAMPLE"], "UNDER_SAMPLED": ["UNDER_SAMPLED"],
                "LOW_GROUP_MEAN": ["GROUP_MEAN_FAIL"]}
    out = []
    for issue in data["planted"].itertuples():
        pours = issue.pour_id.split(";")
        if issue.type == "SUPPLIER_DRIFT":
            found = [f"{b} CUSUM on {timing[b]}" for b in cusum.BASES if timing[b]]
            caught = bool(found)
        else:
            wanted = [(p, r) for p in pours for r in expected[issue.type]]
            caught = all(w in flags for w in wanted)
            found = sorted({r for p, r in flags if p in pours and (p, r) in wanted})
        if issue.type == "LOW_GROUP_MEAN":
            ids = set(issue.sample_id.split(";"))
            caught = caught and any(set(g["rows"]["sample_id"]) == ids and g["mean_ok"] is False
                                    and all(g["individual_ok"]) for g in groups)
        out.append({"issue_id": issue.issue_id, "type": issue.type, "pours": ", ".join(pours),
                    "expected": issue.expected_flag, "raised": ", ".join(found), "caught": bool(caught)})
    return pd.DataFrame(out)


def _causes(data, flags, twin_flags):
    """PLANTED: the target of a planted problem. CHANCE: also raised on the clean
    twin. DRIFT and KNOCK_ON: raised only because of a planted weak strength, on a
    drifted pour or on another pour (shared group or affected quantity)."""
    targets, drifted = set(), set()
    reasons = {"BAD_BATCH": {"EARLY_WARNING_7D", "INDIVIDUAL_FAIL", "GROUP_MEAN_FAIL"},
               "SLUMP_OUT_OF_RANGE": {"SLUMP_PLACED"}, "INVALID_SAMPLE": {"INVALID_SAMPLE"},
               "UNDER_SAMPLED": {"UNDER_SAMPLED"}, "LOW_GROUP_MEAN": {"GROUP_MEAN_FAIL"}}
    for issue in data["planted"].itertuples():
        pours = issue.pour_id.split(";")
        if issue.type == "SUPPLIER_DRIFT":
            drifted = set(pours)
        else:
            targets |= {(p, r) for p in pours for r in reasons[issue.type]}
    rows = []
    for pour_id, reason in sorted(flags):
        flag = (pour_id, reason)
        if flag in twin_flags and reason in ("EARLY_WARNING_7D", "INDIVIDUAL_FAIL", "GROUP_MEAN_FAIL"):
            cause = "CHANCE"
        elif flag in targets:
            cause = "PLANTED"
        elif flag in twin_flags:
            cause = "CHANCE"
        else:
            cause = "DRIFT" if pour_id in drifted else "KNOCK_ON"
        rows.append({"pour_id": pour_id, "reason": reason, "cause": cause})
    return pd.DataFrame(rows)


def check(data, con):
    """Compare the views with the rules, the answer key and the clean twin."""
    ours, theirs = rule_flags(data), view_flags(con)
    twin = simulate_site.generate(shifts=False)
    twin_flags = rule_flags(twin)
    series = cusum_frame(sample_table(data))
    clean = series[series["is_signal"] & (series["supplier_id"] != config.DRIFT_SUPPLIER)]
    false_alarms = (clean.groupby(["supplier_id", "basis"])
                    .agg(results_in_signal=("seq", "size"), first_signal=("test_date", "min")).reset_index())
    return {"issues": _issues(data, theirs), "flags": _causes(data, theirs, twin_flags),
            "false_positives": theirs - ours, "missed_by_views": ours - theirs,
            "masked": twin_flags - theirs, "timing": drift_timing(data),
            "twin_timing": drift_timing(twin), "cusum_false_alarms": false_alarms}


def _md(frame):
    head = "| " + " | ".join(frame.columns) + " |"
    rule = "|" + "---|" * len(frame.columns)
    body = ["| " + " | ".join(str(v) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([head, rule, *body])


def write_report(data, con, path):
    found = check(data, con)
    issues, flags, timing = found["issues"].copy(), found["flags"], found["timing"]
    issues["caught"] = issues["caught"].map({True: "YES", False: "NO"})
    status = pd.read_sql("SELECT pour_id, status, volume_m3 FROM v_pour_status", con)
    flagged = status[status["status"].isin(["HOLD", "INVESTIGATE"])].copy()
    causes = flags.groupby("pour_id")["cause"].agg(set)
    flagged["cause"] = ["chance only" if causes[p] == {"CHANCE"} else "planted problem involved"
                        for p in flagged["pour_id"]]
    pours = (flagged.groupby(["status", "cause"])
             .agg(pours=("pour_id", "size"), volume_m3=("volume_m3", "sum")).reset_index())
    pours["volume_m3"] = pours["volume_m3"].round().astype(int)
    by_cause = (flags.groupby(["reason", "cause"]).size().unstack(fill_value=0)
                .reindex(columns=["PLANTED", "DRIFT", "KNOCK_ON", "CHANCE"], fill_value=0).reset_index())

    when = lambda d: d or "never"
    early, late, t11 = timing["7D_PREDICTED"], timing["28D"], timing["TABLE11"]
    before = lambda d: "yes" if d and (not t11 or d < t11) else "**no**"
    order = pd.DataFrame([["28-day CUSUM", when(late), before(late)],
                          ["7-day predicted CUSUM (early watch, own rule)", when(early), before(early)],
                          ["First failed Table 11 group with drifted results", when(t11), "-"]],
                         columns=["Method", "Drift seen on", "Before Table 11?"])
    alarms = found["cusum_false_alarms"]
    chance = flags[flags["cause"] == "CHANCE"]
    text = f"""# Validation report

SIMULATED SITE DATA (seed {config.SEED}). This shows that the checks work on
planted problems. It says nothing about any real site or supplier.

## Result

- Planted problems caught: **{(issues['caught'] == 'YES').sum()} of {len(issues)}**.
- False positives (a view flags what the rules do not justify): **{len(found['false_positives'])}**.
- Flags the rules require but the views do not raise: **{len(found['missed_by_views'])}**.
- Flags on pours with no planted cause (chance): **{len(chance)}**. These are correct
  by IS 456 or by my own rules, but the concrete behind them was generated as sound.
- CUSUM false alarms on suppliers with no planted drift: **{len(alarms)}** (listed below).

## Planted problems

{_md(issues)}

## Did the drift show before Table 11 failed?

{_md(order)}

The brief asks for the CUSUM to signal before Table 11 fails. Read the row for each
method. The early watch is earlier because it does not wait 28 days, but it is much
noisier: on many sites it also flags suppliers that have not drifted. Read
`outputs/seed_study.md` before relying on it. A signal is a reason to look, not proof.

## Every flag, by cause

One count per pour and reason.

{_md(by_cause)}

- PLANTED: the direct target of a planted problem.
- DRIFT: raised on a drifted supplier C pour only because of the drift.
- KNOCK_ON: raised on another pour only because of a planted weak strength (shared
  Table 11 group or Cl. 16.3 affected quantity).
- CHANCE: the clean twin (same random draws, no planted weak strength) raises it too.

Chance flags that disappear when the planted strengths are added (masked): {len(found['masked'])}.

## Pours held or to be investigated

{_md(pours)}

## CUSUM false alarms

{_md(alarms) if len(alarms) else 'None.'}

## How this was checked

1. Each flag was worked out again from the raw tables with `src/rules.py`, without
   the SQL views, and the two sets were compared.
2. The planted problems were compared with `data/processed/planted_issues.csv`,
   which is written before any rule runs.
3. Causes come from the clean twin data set.

Limits: one seed; the simulator and the checks share `config.py`; a wrong code value
would pass this validation. `outputs/seed_study.md` repeats the drift test on many seeds.
"""
    path.write_text(text, encoding="utf-8", newline="\n")
    return found


def run():
    con = build_db.connect(config.DB_PATH)
    path = config.OUTPUT_DIR / "validation_report.md"
    found = write_report(simulate_site.generate(), con, path)
    con.close()
    print(f"Planted caught {found['issues']['caught'].sum()}/{len(found['issues'])}, "
          f"false positives {len(found['false_positives'])}, missed by views {len(found['missed_by_views'])}. "
          f"Report: {path.name}")
