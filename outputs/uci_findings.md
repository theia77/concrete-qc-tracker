# UCI strength-age findings

Laboratory data (Yeh, 1998). Used for strength-gain behaviour only, not as site results.

1. OPC-only mixes reach a median 65% of 28-day strength at 7 days (10th percentile 55%, 90th 76%, n = 45).
2. Other mix types: OPC+flyash has no mix tested at both 7 and 28 days, so no ratio can be stated; OPC+slag has a median of 56% (n = 58), below OPC-only; OPC+slag+flyash has a median of 65% (n = 11), above OPC-only.
3. The simulation and the 7-day warning line use R7_MEDIAN = 0.6462 and R7_P10 = 0.5513 (OPC_only, n = 45). Both are my own rule, not IS values.
4. On mixes held out from training, gradient boosting on all 8 inputs scores R² = 0.82 (MAE 5.3 MPa). Age alone (log curve per mix type) scores R² = 0.26 (MAE 11.0 MPa), so mix proportions matter far more for prediction than age alone.
5. 114 of 427 mixes have both a 7-day and a 28-day result, and 0 of them report a higher strength at 7 days than at 28.

## 7/28-day ratio by mix type

| mix_type | n | mean | median | p10 | p90 |
|---|---|---|---|---|---|
| all mixes | 114 | 0.632 | 0.625 | 0.456 | 0.819 |
| OPC_only | 45 | 0.650 | 0.646 | 0.551 | 0.765 |
| OPC+flyash | 0 | - | - | - | - |
| OPC+slag | 58 | 0.605 | 0.563 | 0.444 | 0.829 |
| OPC+slag+flyash | 11 | 0.704 | 0.655 | 0.559 | 0.893 |

## Model scores (20% of mixes held out)

| model | a | b | n_train | n_test | r2 | mae_mpa |
|---|---|---|---|---|---|---|
| a*ln(age)+b, OPC_only | 6.241 | 10.386 | 167 | 64 | 0.153 | 11.682 |
| a*ln(age)+b, OPC+flyash | 8.517 | 3.718 | 202 | 37 | 0.441 | 6.549 |
| a*ln(age)+b, OPC+slag | 8.126 | 11.337 | 262 | 47 | 0.139 | 15.226 |
| a*ln(age)+b, OPC+slag+flyash | 8.788 | 10.195 | 168 | 45 | 0.343 | 9.201 |
| a*ln(age)+b, all types together | - | - | 799 | 193 | 0.260 | 10.983 |
| gradient boosting, 8 inputs | - | - | 799 | 193 | 0.817 | 5.294 |
