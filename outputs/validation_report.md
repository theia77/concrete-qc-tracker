# Validation report

SIMULATED SITE DATA (seed 42). This shows that the checks work on
planted problems. It says nothing about any real site or supplier.

## Result

- Planted problems caught: **6 of 6**.
- False positives (a view flags what the rules do not justify): **0**.
- Flags the rules require but the views do not raise: **0**.
- Flags on pours with no planted cause (chance): **12**. These are correct
  by IS 456 or by my own rules, but the concrete behind them was generated as sound.
- CUSUM false alarms on suppliers with no planted drift: **4** (listed below).

## Planted problems

| issue_id | type | pours | expected | raised | caught |
|---|---|---|---|---|---|
| I1 | SUPPLIER_DRIFT | P0029, P0043, P0045, P0049 | CUSUM signal for supplier C | 28D CUSUM on 2025-07-11, 7D_PREDICTED CUSUM on 2025-06-13 | YES |
| I2 | BAD_BATCH | P0034 | EARLY_WARNING_7D then INDIVIDUAL_FAIL (INVESTIGATE) | EARLY_WARNING_7D, INDIVIDUAL_FAIL | YES |
| I3 | SLUMP_OUT_OF_RANGE | P0025 | SLUMP_PLACED (HOLD) | SLUMP_PLACED | YES |
| I4 | INVALID_SAMPLE | P0031 | INVALID_SAMPLE (HOLD) | INVALID_SAMPLE | YES |
| I5 | UNDER_SAMPLED | P0006 | UNDER_SAMPLED (HOLD) | UNDER_SAMPLED | YES |
| I6 | LOW_GROUP_MEAN | P0019 | GROUP_MEAN_FAIL (INVESTIGATE) | GROUP_MEAN_FAIL | YES |

## Did the drift show before Table 11 failed?

| Method | Drift seen on | Before Table 11? |
|---|---|---|
| 28-day CUSUM | 2025-07-11 | **no** |
| 7-day predicted CUSUM (early watch, own rule) | 2025-06-13 | yes |
| First failed Table 11 group with drifted results | 2025-07-04 | - |

The brief asks for the CUSUM to signal before Table 11 fails. Read the row for each
method. The early watch is earlier because it does not wait 28 days, but it is much
noisier: on many sites it also flags suppliers that have not drifted. Read
`outputs/seed_study.md` before relying on it. A signal is a reason to look, not proof.

## Every flag, by cause

One count per pour and reason.

| reason | PLANTED | DRIFT | KNOCK_ON | CHANCE |
|---|---|---|---|---|
| EARLY_WARNING_7D | 1 | 0 | 0 | 3 |
| GROUP_MEAN_FAIL | 1 | 1 | 2 | 4 |
| INDIVIDUAL_FAIL | 1 | 0 | 0 | 5 |
| INVALID_SAMPLE | 1 | 0 | 0 | 0 |
| SLUMP_PLACED | 1 | 0 | 0 | 0 |
| UNDER_SAMPLED | 1 | 0 | 0 | 0 |

- PLANTED: the direct target of a planted problem.
- DRIFT: raised on a drifted supplier C pour only because of the drift.
- KNOCK_ON: raised on another pour only because of a planted weak strength (shared
  Table 11 group or Cl. 16.3 affected quantity).
- CHANCE: the clean twin (same random draws, no planted weak strength) raises it too.

Chance flags that disappear when the planted strengths are added (masked): 0.

## Pours held or to be investigated

| status | cause | pours | volume_m3 |
|---|---|---|---|
| HOLD | planted problem involved | 2 | 162 |
| INVESTIGATE | chance only | 6 | 1125 |
| INVESTIGATE | planted problem involved | 6 | 340 |

## CUSUM false alarms

| supplier_id | basis | results_in_signal | first_signal |
|---|---|---|---|
| A | 28D | 2 | 2025-02-25 |
| A | 7D_PREDICTED | 1 | 2025-02-04 |
| B | 28D | 1 | 2025-06-03 |
| B | 7D_PREDICTED | 7 | 2025-01-25 |

## How this was checked

1. Each flag was worked out again from the raw tables with `src/rules.py`, without
   the SQL views, and the two sets were compared.
2. The planted problems were compared with `data/processed/planted_issues.csv`,
   which is written before any rule runs.
3. Causes come from the clean twin data set.

Limits: one seed; the simulator and the checks share `config.py`; a wrong code value
would pass this validation. `outputs/seed_study.md` repeats the drift test on many seeds.
