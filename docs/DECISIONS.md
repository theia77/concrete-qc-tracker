# Decisions that add to or change the project brief

Agreed on 2026-12-13.

## Simulation
1. The planted bad batch also gets a slow 7-day ratio (R7_P10), so the warning
   fires. With the median ratio it is close to a coin flip (about 19.4 MPa against a
   19.3 MPa line for M35), so the 7-day rule can miss a batch like this.
2. Random Table 11 failures in otherwise good data are kept and reported
   separately from planted problems. A false positive is a flag the rules do not
   justify.
3. The as-of date is 10 days after the last pour, so some results are pending.
4. Supplier bias is 0 for all three suppliers. Supplier C's drift is the only
   planted shift in the mean.
5. The 100-150 mm slump range is a project specification (IS 456 Cl. 7.1 suggests
   75-100 mm for pumped concrete).

## Simulation details added in Phase 5
- The invalid sample has one cube 25% below the other two. The brief's 20% gives a
  14.3% deviation from the average, which Cl. 15.4 counts as valid.
- A truck with slump outside the range is turned away and replaced. Only the
  planted truck is placed out of range.
- Suppliers are allotted in shuffled blocks of 20 pours, so shares stay near
  45/35/20.
- For Phase 6: the standard deviation of a Table 11 group uses only the results up
  to that group, so groups before the 30th result use Table 8.

## Schema and view rules (from the Phase 3 schema review)
- One sample per truck, only from placed trucks, with cubes numbered 1 to 3.
- A sample with fewer or more than 3 cubes at an age is `INCOMPLETE`, not valid.
- Table 11 groups are ordered by test date, then truck arrival time, then sample id.
  The brief's `test_date, sample_id` would sort `S10` before `S2` on the same day.
- Affected quantity counts only placed trucks of the same grade.
- The 15% validity test allows for floating point error, so exactly 15% is valid.
- To test on the generated data: test date = cast date + age, and pour volume =
  sum of placed truck volumes.

## Pour status
- A `HOLD` caused only by the 7-day warning is released once every 28-day sample
  of the pour is in a passing Table 11 group. Other holds stay.
- A pour waiting for its group of four is `PENDING_28D` with reason
  `GROUP_INCOMPLETE`.

## Extra conclusions
1. **Concrete at risk:** pours, floors and m3 affected by a failed group
   (IS 456 Cl. 16.3).
2. **Warning scorecard:** days of notice given by the 7-day warning, what it
   missed and what it wrongly flagged.
3. **Testing fault or supplier fault:** scatter within a sample against scatter
   between batches.

## Phase 7: early watch and validation
- A second CUSUM runs on 28-day strength predicted as 7-day / R7_MEDIAN, with the
  same k and h. The 28-day CUSUM stays. Neither is an acceptance rule.
- k and h are not tuned to any seed. On 100 simulated sites the early watch is
  noisy (`outputs/seed_study.md`, run with `python -m src.seed_study`).
- A flag's cause is found by comparing with a clean twin: the same random draws
  without the planted weak strengths.
