# Power BI model

All data is **simulated site data** (seed 42) plus the UCI lab tables. Every file
named below is written to `outputs/powerbi/` by `python run_all.py`. Each table
in Power BI keeps the name of its CSV file.

## Loading

1. Get data > Text/CSV, and load every file in `outputs/powerbi/`.
2. In Power Query, check the column types. Power BI usually detects them on load;
   if a column came in as text, set it:
   - Date: `calendar[date]`, `v_sample_results[test_date]`, `v_pour_status[cast_date]`,
     `v_7day_warning[test_date]`, `supplier_cusum[test_date]`, `cubes[test_date]`.
   - Whole number: every `age_days`, `floor`, `is_*` and `n_*` column, and `seq`,
     `year`, `month_no`, `iso_week`, `cube_no`, `group_no`. `supplier_cusum[seq]`
     must be a number, or the CUSUM chart puts its points in text order (1, 10, 100, 2).
   - Decimal number: every `_mpa`, `_m3`, `_pct` column, and `cusum`, `z`, `sd_factor`.
3. Mark `calendar` as the date table (Table tools > Mark as date table, column `date`).
4. Turn off Auto date/time (File > Options > Current file > Data load).

## Star schema

`v_pour_status` is used as the **Pours** dimension. It holds every column of
`pours` plus the pour's status, reason codes and recommended action, so the
status needs no extra join. `pours.csv` is also exported for anyone who wants the
raw table.

| Role | Table | Grain |
|---|---|---|
| Fact | `v_sample_results` | one sample at one age (7 or 28 days): the 3-cube mean |
| Fact (detail) | `cubes` | one cube |
| Fact | `v_sample_verdicts` | one sample's Table 11 verdict (PASS / FAIL / PENDING) |
| Fact | `v_7day_warning` | one sample's 7-day check against the early-warning line |
| Fact | `supplier_cusum` | one result in a supplier's CUSUM sequence |
| Fact | `v_supplier_monthly` | one supplier in one month |
| Dimension | `v_pour_status` (Pours) | one pour |
| Dimension | `mixes` | one grade |
| Dimension | `suppliers` | one RMC plant |
| Dimension | `calendar` | one day (whole months) |

Reference tables with no relationship: `rules` (every threshold with its clause),
`v_table11_groups`, `v_sd_used`, `v_sampling_check`, `v_slump_check`,
`v_affected_concrete`, `v_warning_scorecard`, `v_scatter`, `actions`.

`result_key` (= `sample_id`-`age_days`) is added to `cubes` and `v_sample_results`
on export, because a sample is tested at two ages and `sample_id` alone is not unique.

## Relationships

All are many-to-one, single direction (the one side filters the many side).

| From (many) | To (one) | Active |
|---|---|---|
| `cubes[result_key]` | `v_sample_results[result_key]` | yes |
| `v_sample_results[pour_id]` | `v_pour_status[pour_id]` | yes |
| `v_sample_verdicts[pour_id]` | `v_pour_status[pour_id]` | yes |
| `v_7day_warning[pour_id]` | `v_pour_status[pour_id]` | yes |
| `v_pour_status[mix_id]` | `mixes[mix_id]` | yes |
| `v_pour_status[supplier_id]` | `suppliers[supplier_id]` | yes |
| `supplier_cusum[supplier_id]` | `suppliers[supplier_id]` | yes |
| `v_supplier_monthly[supplier_id]` | `suppliers[supplier_id]` | yes |
| `v_sample_results[test_date]` | `calendar[date]` | yes |
| `v_7day_warning[test_date]` | `calendar[date]` | yes |
| `supplier_cusum[test_date]` | `calendar[date]` | yes |
| `v_pour_status[cast_date]` | `calendar[date]` | **no** (used through `USERELATIONSHIP`) |

Why the cast-date link is inactive: with it active, a date filter would reach
`v_sample_results` two ways (directly by test date, and through the pour's cast
date), and Power BI rejects that as ambiguous. Results are dated by when they were
tested. Pour counts are dated by when the pour was cast, by switching the
relationship on inside the measure.

Mixes and suppliers filter the results through Pours (a snowflake step), not
directly, for the same reason.

## DAX measures

Put them in a measure table (Enter data > empty table named `Measures`).
`v_sample_verdicts` gives the verdict on the results used for acceptance, so
invalid samples and 7-day results are already left out.

```dax
Pass Rate % (28-day) =
-- Share of judged 28-day results whose Table 11 verdict is PASS (IS 456 Cl. 16.1).
-- PENDING results (group of 4 not complete) are left out of both counts.
VAR Passed = CALCULATE ( COUNTROWS ( v_sample_verdicts ), v_sample_verdicts[verdict] = "PASS" )
VAR Judged = CALCULATE ( COUNTROWS ( v_sample_verdicts ), v_sample_verdicts[verdict] IN { "PASS", "FAIL" } )
RETURN DIVIDE ( Passed, Judged ) * 100

Results Below fck =
-- Valid 28-day results below the characteristic strength. Below fck is allowed
-- for some results by Table 11; this counts them, it does not fail them.
COUNTROWS (
    FILTER (
        v_sample_results,
        v_sample_results[age_days] = 28
            && v_sample_results[status] = "VALID"
            && v_sample_results[mean_mpa] < v_sample_results[fck_mpa]
    )
)

Invalid Samples =
-- A cube more than 15% from its sample mean (IS 456 Cl. 15.4).
CALCULATE ( COUNTROWS ( v_sample_results ), v_sample_results[status] = "INVALID" )

Pours on Hold =
CALCULATE (
    COUNTROWS ( v_pour_status ),
    v_pour_status[status] = "HOLD",
    USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] )
)

Pours to Investigate =
CALCULATE (
    COUNTROWS ( v_pour_status ),
    v_pour_status[status] = "INVESTIGATE",
    USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] )
)

Avg Strength vs Target =
-- Mean of (valid 28-day result - target mean of its grade), in MPa.
-- Negative means the concrete is weaker than the mix was designed for.
AVERAGEX (
    FILTER (
        v_sample_results,
        v_sample_results[age_days] = 28 && v_sample_results[status] = "VALID"
    ),
    v_sample_results[mean_mpa] - RELATED ( mixes[target_mean_mpa] )
)

7-Day Warnings =
-- Samples whose 7-day mean is below fck x R7_P10 (OWN RULE, early warning only).
SUM ( v_7day_warning[is_warning] )

Supplier Share =
-- Share of poured volume, by supplier. Use with suppliers[supplier_id] on an axis.
DIVIDE (
    CALCULATE ( SUM ( v_pour_status[volume_m3] ), USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] ) ),
    CALCULATE ( SUM ( v_pour_status[volume_m3] ), ALL ( suppliers ), USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] ) )
) * 100
```

`src/dashboard.py` (`measures`) works out the same eight figures from the same
CSV files, and `tests/test_exports.py` checks them against SQL. The figures on
the HTML preview are therefore the figures these measures should show with no
filter applied.

## Pages

Every page title and chart title carries "SIMULATED SITE DATA".

### 1. Overview

- Cards: total pours, Pours on Hold, Pours to Investigate, Pass Rate % (28-day),
  Results Below fck, Invalid Samples, 7-Day Warnings, Avg Strength vs Target.
- Matrix: rows `v_pour_status[floor]`, columns `v_pour_status[element]`, values the
  first `v_pour_status[status]`. Conditional formatting by rules on the status text:
  ACCEPT green, HOLD amber, INVESTIGATE red, PENDING_28D grey. Keep the text in
  the cell, so status never rests on colour alone.
- Scatter: x `v_sample_results[test_date]`, y `mean_mpa`, legend `suppliers[supplier_id]`,
  small multiples by `mixes[grade]`, filter `age_days = 28` and `status = VALID`.
  Add constant lines for fck, fck - 3 and the target mean of each grade
  (Analytics pane, or a line measure per grade).

### 2. Supplier quality

- Line chart: x `supplier_cusum[seq]`, y `supplier_cusum[cusum]`, small multiples
  by `supplier_id`, legend `basis` (28D and 7D_PREDICTED), constant line at -4
  (the decision limit h, OWN RULE).
- Line charts: x `v_supplier_monthly[month]`, y `mean_minus_target_mpa`,
  `sd_of_margin_mpa` and `pct_below_fck`, legend `supplier_id`. One chart per
  measure: never two y-axes.
- Bar: Supplier Share by `suppliers[supplier_id]`.

### 3. Pour drill-down

- Table: `v_pour_status` pour_id, cast_date, floor, element, grade (from `mixes`),
  supplier_id, volume_m3, status, reason_codes, recommended_action.
- Table: `cubes` cube_id, age_days, cube_no, test_date, strength_mpa, with
  `v_sample_results[mean_mpa]`, `max_dev_pct` and `status`. Clicking a pour in the
  first table filters this one.
- Slicers: status, supplier, grade.
