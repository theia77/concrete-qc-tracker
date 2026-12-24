# Concrete QC and IS 456 compliance tracker

A tool that checks concrete cube, sampling and slump records against IS 456:2000
(up to Amendment 6) and IS 4926, and classifies every pour as **accept**, **hold**,
**investigate** or **pending**. IS 516 and IS 1199 are the test methods.
Each flag traces back to an IS clause or to a rule I defined and labelled as my own.

It uses 7- and 28-day cube strength, slump, grade and supplier data. Strength-age
behaviour comes from the UCI concrete dataset (1,030 lab tests). **The site records
are simulated**: a G+22 residential tower with problems planted on purpose, so it
can be shown that the checks find them.

Python, SQLite (SQL views), pandas, scikit-learn, Plotly, Power BI model with DAX.

**[Open the live dashboard](https://theia77.github.io/concrete-qc-tracker/)** (nothing to install)

![Overview: 55 simulated pours, with the status of each pour by floor](docs/img/overview.png)

## The problem

On site, the 28-day cube result is the only basis for accepting concrete
(IS 456 Cl. 15.1.1). By then the floor above is often cast. The engineer needs to
know three things:

1. Did this pour meet the acceptance criteria, and if not, what concrete is affected?
2. Can the 7-day result give an earlier warning?
3. Is one RMC supplier slowly getting weaker, before it shows up as failed groups?

## What it produces

| Output | What it is |
|---|---|
| `outputs/concrete_qc.db` | SQLite database: raw tables, a `rules` table and SQL views that run every check |
| `outputs/dashboard.html` | Preview of the report in a browser: overview, supplier quality, pour drill-down |
| `outputs/powerbi/*.csv` + `powerbi/MODEL.md` | One CSV per view, a calendar, and the Power BI model: relationships and 11 DAX measures |
| `powerbi/ConcreteQC.pbip` | The Power BI report: 3 pages (overview, supplier quality, pour drill-down) over the CSVs, 11 DAX measures |
| `outputs/validation_report.md` | Every planted problem against what the checks raised |
| `outputs/uci_findings.md` | Strength-age analysis of the lab data and the 7/28-day ratio |
| `outputs/seed_study.md` | The supplier-drift test repeated on 100 simulated sites |

The [live dashboard](https://theia77.github.io/concrete-qc-tracker/) is the same file as
`outputs/dashboard.html`. To open it from a local copy, it needs `outputs/plotly.min.js` next to it.
In Power BI Desktop, open `powerbi/ConcreteQC.pbip`, set `CsvFolder` (Transform data >
Edit parameters) to the full path of your `outputs/powerbi` folder, and select Refresh.

### One pour, from status to cubes

P0034 is a planted bad batch. The 7-day mean of 16.0 MPa was below the 19.3 MPa warning
line, and 21 days later the 28-day mean of 29.9 MPa failed the individual limit of 32 MPa.

![Cube results and recommended action for pour P0034](docs/img/pour-drilldown.png)

### Supplier drift

Supplier C was planted to weaken by one standard deviation over six weeks. Suppliers A and
B were not, and their signals are false alarms.

![CUSUM chart for each supplier](docs/img/supplier-cusum.png)

## Data

**UCI Concrete Compressive Strength** (I-Cheng Yeh, 1998, *Cement and Concrete
Research* 28(12); [UCI repository](https://archive.ics.uci.edu/dataset/165), CC BY 4.0).
1,030 lab tests: each row is one mix tested at one age. They are lab specimens,
many with slag, fly ash and superplasticizer, so they are used **only** for how
strength grows with age, never as site results. Cleaning (exact duplicates removed, repeat tests averaged,
range checks flagged, not deleted) leaves 992 rows and 427 mixes; 114 mixes have
both a 7-day and a 28-day result.

**Simulated site** (seed 42): raft, one basement and 22 floors. 55 pours,
4,594 m³, 697 truck deliveries, 262 samples, 1,521 cubes, from three RMC suppliers
(about 45/35/20%). Grades: raft M40, basement walls M35, columns M40/M35/M30 by
floor band, slabs and beams M30. Batch strength follows the target mean and
IS 456 standard deviations. The median 7/28-day ratio comes from the UCI analysis; its
spread (0.04) and the scatter between cubes (3.5%) are my own assumptions. Every simulated row has `is_simulated = 1`, and every chart title says
"SIMULATED SITE DATA".

## The rules

Every threshold lives in `config.py` and is copied into the `rules` table with its
source. IS = from an Indian Standard; OWN = my own rule, with the reason.

| Check | Rule | Source |
|---|---|---|
| Target mean | max(fck + 1.65 s, fck + X) | IS 10262:2019 Cl. 4.2, Table 1 |
| Standard deviation | Table 8 assumed s (5.0 MPa for M30-M50) until a grade has 30 valid results, then the established s | IS 456 Table 8 (Amd. 4), Cl. 9.2.4 |
| Sampling | 1-5 m³: 1 sample; 6-15: 2; 16-30: 3; 31-50: 4; then +1 per extra 50 m³ or part | IS 456 Cl. 15.2.2 |
| Validity | Sample = 3 cubes. Invalid if a cube differs from the mean by more than 15% | IS 456 Cl. 15.3, 15.4 |
| Acceptance | Consecutive non-overlapping groups of 4 valid 28-day results. Group mean ≥ max(fck + 0.825 s rounded to 0.5, fck + 3) **and** every result ≥ fck − 3 | IS 456 Cl. 16.1, Table 11 (Amd. 4, 2013) |
| Concrete at risk | A failed group puts every batch from its first to last sample at risk; a failed result only its own batch | IS 456 Cl. 16.3 |
| Cores | Required when cube results raise doubt. At least 3; average equivalent cube strength ≥ 85% of the specified strength, none below 75% | IS 456 Cl. 17.3 (Amd. 6, 2024), 17.4 |
| 7-day early warning | Warn if the 7-day mean < fck × 0.5513 | OWN (see below) |
| Slump | 125 mm specified, ±25 mm at discharge (pumped RMC). Out of range: reject the truck, or hold the pour if it was placed | OWN (project spec); tolerance from IS 4926 Cl. 6.2.1 |
| Supplier drift | Lower CUSUM on z = (x − target) / s with k = 0.5, signal below h = −4 | OWN (NIST/SEMATECH e-Handbook 6.3.2.3.1) |

The pre-amendment Table 11 values (fck + 4 / fck − 4) are deliberately not used.
Every clause was read in the text of the BIS document (public copies) on 2026-12-23.
`docs/IS_CODES.md` lists them, with the amendments, what was not read, and answers to
the questions an engineer is likely to ask.

### How the 7-day line was set

IS 456 does not accept or reject concrete at 7 days, so this is an early warning, never an
acceptance rule. From the UCI data, OPC-only mixes reach a median 64.6% of their
28-day strength at 7 days; the 10th percentile is 55.1% (n = 45). A mix that only
just reaches fck at 28 days, and gains strength as slowly as the slowest 10% of
OPC mixes, would show fck × 0.5513 at 7 days. A 7-day result below that is hard
to explain unless the concrete is weak. For M35 the line is 19.3 MPa.

### Pour status

| Status | When | Recommended action |
|---|---|---|
| ACCEPT | Valid 28-day results, and every Table 11 group the pour belongs to passes | None |
| PENDING_28D | No 28-day verdict yet, no warning | Wait for results |
| HOLD | 7-day warning, slump out of range but placed, an invalid sample, or fewer samples than Cl. 15.2.2 requires | Keep spare cubes for a 56-day test, don't strip props early, inform the PMC |
| INVESTIGATE | A 28-day result fails Table 11 (a) or (b) | Stop loading the element and inform the PMC; at least 3 cores (IS 456 Cl. 17.3 and 17.4, IS 516 Part 4); UPV and rebound hammer together (IS 516 Part 5 Sec 1 and 4) to help show the extent, not instead of cores; if the cores fail, refer to the structural designer |

INVESTIGATE beats HOLD, which beats PENDING and ACCEPT. A hold caused only by the
7-day warning is released when the pour's 28-day results pass.

## Method

1. **UCI analysis** (`src/uci_analysis.py`): clean, pair 7- and 28-day results of
   the same mix, compute the ratio by mix type, fit strength-age models. The
   held-out test is split by mix, so no mix is in both training and test.
2. **Database** (`src/build_db.py`, `sql/`): tables with CHECK constraints and
   foreign keys; the `rules` table is filled from `config.py`.
3. **Simulation** (`src/simulate_site.py`): pours, trucks, samples and cubes.
   The list of planted problems is written to `data/processed/planted_issues.csv`
   **before** any check runs.
4. **Checks** (`sql/10_...` to `sql/20_...`): every IS check is a SQL view.
   Table 11 groups use `ROW_NUMBER()` per grade. The CUSUM is in `src/cusum.py`.
5. **Validation** (`src/validate.py`): every flag is worked out again from the raw
   tables in Python (`src/rules.py`), without the SQL views, and compared. A
   "clean twin" site (the same random draws without the planted problems) shows
   which flags are caused by the planted problems and which happen by chance.
6. **Exports, dashboard and Power BI report** (`src/export_powerbi.py`, `src/dashboard.py`,
   `src/build_pbip.py`).

## Results (simulated site)

**All 6 planted problems were caught, with 0 false positives** (a false positive
is a flag the rules do not justify).

| Planted problem | Raised |
|---|---|
| Supplier C weakens gradually by 1 s over 6 weeks | CUSUM signal on supplier C |
| One bad M35 column batch at about fck − 5 | 7-day warning, then INVESTIGATE (individual result below fck − 3) |
| One truck at 200 mm slump placed in a slab | HOLD |
| One sample with a cube 25% low | INVALID sample, HOLD, left out of Table 11 |
| A 55 m³ pour with 4 samples (5 required) | UNDER_SAMPLED, HOLD |
| A group of 4 M30 results, none below fck − 3 but mean below fck + 3 | Table 11 (a) group-mean failure |

Pours: 37 accept, 12 investigate, 2 hold, 4 pending. Six of the 12 investigated
pours have no planted cause: random results from sound concrete sometimes fail
Table 11, which is exactly what an engineer would have to investigate on site too.

What the numbers say about the early-warning tools, honestly:

- **7-day warning:** of 7 samples whose own 28-day result fell below fck − 3,
  it warned on 3 and missed 4, with 1 false alarm. It catches clearly weak
  batches; it misses results only a little below the line.
- **CUSUM on 28-day results** flagged supplier C on 2025-07-11, a week **after**
  the first failed Table 11 group with drifted results (2025-07-04). The brief
  wanted it to signal first; on this site it did not.
- **CUSUM on 7-day results** (predicted 28-day strength = 7-day / 0.6462) flagged
  supplier C on 2025-06-13, three weeks earlier. On 100 simulated sites it saw the
  drift before Table 11 on 59%, against 10% for the 28-day CUSUM, but 64% of
  suppliers with no drift also signalled at least once. On this site suppliers A
  and B, which have no planted drift, signalled on both CUSUMs too. It is a reason
  to look, not proof.

UCI lab findings: OPC-only mixes reach a median 65% of 28-day strength at 7 days,
slag mixes 56%. Gradient boosting on all 8 inputs predicts strength on unseen
mixes with R² = 0.82 (MAE 5.3 MPa); age alone gives R² = 0.26.

## How to run

Python 3.11, from the project folder:

```
python -m venv .venv
.venv\Scripts\activate            # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run_all.py                 # under a minute: rebuilds outputs/ and the Power BI project
pytest                            # 203 tests
python -m src.seed_study          # optional: 100 simulated sites, slower
```

Re-running gives identical output: the random seed is set once in `config.py`.

Tests cover the boundary volumes for sampling, exactly 15% vs 15.1% deviation,
Table 11 rounding and each way a group can fail, the switch to the established
SD at 30 results, the 7-day arithmetic, status priority, reproducibility, every
planted problem, and that the dashboard figures match SQL.

## Limits

- **The site data is simulated.** It shows that the checks work on problems I
  planted; it says nothing about any real site or supplier. The simulator and the
  checks share `config.py`, so `tests/test_is_code_values.py` compares the code values
  with numbers typed in separately from the IS texts.
- The UCI data is from a lab and has many slag and fly-ash mixes. The 7-day line
  uses its OPC-only mixes (n = 45), and IS 456 has no 7-day acceptance criterion.
- The 7-day line, the slump range, k and h of the CUSUM are my own choices. k and h
  were not tuned.
- The IS texts were read in public copies, up to IS 456 Amendment 6 (June 2024).
  Amendment 3 was not read; Amendment 4 replaced the table it changed. Confirm on the
  BIS portal before using a value on a real project.
- The standard deviation is pooled per grade, not per supplier (IS 456
  Cl. 9.2.4.1(b) asks for a separate one when production changes significantly).
- Table 11 Note 2 (small quantities, up to 30 m³) is not applied, because quantity is
  read per grade. Read per pour, two pours (P0042, P0044) would pass instead of
  INVESTIGATE; see `docs/IS_CODES.md`.
- The Power BI report (`powerbi/ConcreteQC.pbip`) was built and checked in Power BI
  Desktop 2.160 on one Windows laptop. It has not been published to the Power BI service.
- The tracker supports decisions. It does not replace the engineer-in-charge or the PMC.

## Project layout

```
config.py              every threshold, with its clause or OWN RULE
run_all.py             the whole pipeline
data/raw/data.csv      UCI file, untouched
data/processed/        cleaned UCI data, planted_issues.csv (answer key)
sql/                   schema, rules and the numbered check views
src/                   analysis, simulation, CUSUM, validation, exports, dashboard
tests/                 pytest
powerbi/MODEL.md       Power BI model and DAX
powerbi/ConcreteQC.*   Power BI project (report and model), written by src/build_pbip.py
docs/                  IS code register, design decisions
outputs/               database, dashboard, reports, Power BI CSVs
```
