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

Put them in a measure table (Enter data > empty table named `QC Measures`; Power BI reserves the name `Measures`).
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

Total Pours =
CALCULATE ( COUNTROWS ( v_pour_status ), USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] ) )

Worst Status =
-- The most serious status among the pours in context, in the same order of
-- priority as v_pour_status: INVESTIGATE, HOLD, PENDING_28D, ACCEPT.
VAR S = CALCULATETABLE ( VALUES ( v_pour_status[status] ), USERELATIONSHIP ( v_pour_status[cast_date], calendar[date] ) )
RETURN
    SWITCH (
        TRUE (),
        "INVESTIGATE" IN S, "INVESTIGATE",
        "HOLD" IN S, "HOLD",
        "PENDING_28D" IN S, "PENDING_28D",
        "ACCEPT" IN S, "ACCEPT"
    )

Status Colour =
-- Cell background for the floor x element matrix: a light tint of each status
-- colour (the same tints as outputs/dashboard.html), so the status text
-- in the cell stays readable.
SWITCH (
    [Worst Status],
    "INVESTIGATE", "#FBE3E3",
    "HOLD", "#FFF4D6",
    "PENDING_28D", "#F0EFEE",
    "ACCEPT", "#E3F5E6"
)
```

The last three measures serve the report pages: `Total Pours` for the card,
`Worst Status` and `Status Colour` for the floor x element matrix.

`src/dashboard.py` (`measures`) works out the same eight figures from the same
CSV files, and `tests/test_exports.py` checks them against SQL. The figures on
the HTML preview are therefore the figures these measures should show with no
filter applied.

## Report file

`powerbi/ConcreteQC.pbip` is the finished report, as a Power BI project (plain
JSON and text, PBIR format). `src/build_pbip.py` writes it from this document:
the measures are the DAX block above and the relationships the table above, so
the two cannot drift. `python run_all.py` rebuilds it.

1. Open `powerbi/ConcreteQC.pbip` in Power BI Desktop (2.160 or later was used).
2. In Transform data > Edit parameters, set `CsvFolder` to the full path of your
   `outputs/powerbi` folder. The file ships with an example path.
3. Select Refresh.

All 11 measures were run in Power BI Desktop's engine on 2026-12-16. With no
filter, and split by supplier, grade and month, they gave the same figures as
pandas and the SQL views. All three pages were opened in Power BI Desktop and checked.

## Pages

Every page title and chart title carries "SIMULATED SITE DATA". Page size 1280 x 720.

### 1. Overview

- Cards: Total Pours, Pours on Hold, Pours to Investigate, Pass Rate % (28-day),
  Results Below fck, Invalid Samples, 7-Day Warnings, Avg Strength vs Target.
- Matrix: rows `v_pour_status[floor]` (top floor first), columns
  `v_pour_status[element]`, value `Worst Status`, cell background `Status Colour`.
  The status text stays in the cell, so status never rests on colour alone.
- One chart per grade (M30, M35, M40): each valid 28-day result as a dot, x
  `v_sample_results[arrival_time]` (cast time), y `mean_mpa`, legend `supplier_id`,
  with constant lines at fck, fck - 3 and the target mean. It is a line chart
  with the line width set to 0, because a Power BI scatter chart does not
  accept a date on its x-axis. `arrival_time` is unique for every valid 28-day
  result, so each dot is one result. Plotting by test date would average results
  tested on the same day and could hide a failing one (P0034 at 29.9 MPa
  would be averaged with 47.3 and 41.8).

### 2. Supplier quality

- One CUSUM chart per supplier: x `supplier_cusum[seq]`, y `cusum`, legend `basis`
  (28D in the supplier's colour, 7D_PREDICTED in grey), drawn as steps, constant
  line at h = -4 (the decision limit, OWN RULE).
- Line charts: x `v_supplier_monthly[month]`, y `mean_minus_target_mpa`,
  `sd_of_margin_mpa` and `pct_below_fck`, legend `supplier_id`. One chart per
  measure: never two y-axes.
- Bar: Supplier Share by `suppliers[supplier_id]`.

Supplier colours are fixed per supplier (A #00A392, B #C4501C, C #C29200), as on
the HTML dashboard, so a filter never repaints a supplier.

### 3. Pour drill-down

- Slicers (dropdown): status, supplier, grade.
- Table: `v_pour_status` pour_id, cast_date, floor, element, grade (from `mixes`),
  supplier_id, volume_m3, status, reason_codes, recommended_action.
- Table: `cubes` cube_id, age_days, cube_no, test_date, strength_mpa, with
  `v_sample_results[mean_mpa]`, `max_dev_pct` and `status`. Clicking a pour in the
  first table filters this one, through the relationships
  pour > sample result > cube.
