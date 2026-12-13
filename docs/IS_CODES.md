# Indian Standards used by this tracker

How each entry was checked:

- **A**: read in the text of the standard
- **B**: third-party or secondary copy, not an official BIS text
- **C**: listing or search summary only, or not confirmed

Check every B and C item against the official BIS text before quoting it.

## Codes that drive a rule

| Code | Clause | Used for | Check |
|---|---|---|---|
| IS 456:2000 | 9.2.4 | Standard deviation per grade, established from at least 30 results | A |
| IS 456:2000 | Table 8 | Assumed standard deviation (same values as IS 10262 Table 2) | B |
| IS 456:2000 | 15.1.1 | 7-day tests are optional; only the 28-day result decides acceptance | A |
| IS 456:2000 | 15.2.2 | Minimum number of samples per quantity of concrete | A (table partly garbled), B |
| IS 456:2000 | 15.3, 15.4 | 3 specimens per sample; invalid if one varies more than 15% from the average | A |
| IS 456:2000 | 16.1 | Both the group mean and each individual result must comply | A |
| IS 456:2000 | 16.3 | A failed group puts all batches from its first to last sample at risk; a failed individual result only its own batch | A |
| IS 456:2000, Amendment 4 | Table 11 | Mean >= fck + 0.825s (nearest 0.5) or fck + 3, whichever is greater; individual >= fck - 3 | B (the copy read is the unamended 2000 text) |
| IS 456:2000 | 17.4 | Cores: at least 3; average >= 85% and none below 75% | A |
| IS 10262:2019 | 4.2, Table 1 | Target mean = higher of fck + 1.65s and fck + X | B |
| IS 516 (Part 1/Sec 1):2021 | - | Cube compressive strength test | C |
| IS 516 (Part 4):2018 | - | Core sampling and testing | C |
| IS 516 (Part 5/Sec 1):2018 | - | Ultrasonic pulse velocity | C |
| IS 516 (Part 5/Sec 4):2020 | - | Rebound hammer (title not confirmed) | C |
| IS 1199 (Part 1):2018 | - | Sampling fresh concrete | C |
| IS 1199 (Part 2):2018 | - | Slump test | C |
| IS 4926:2003 | - | Ready-mixed concrete: sampling at delivery | C |

## Material codes (context only, no rule computes from them)

IS 269 (cement), IS 3812 Part 1 (fly ash), IS 16714 (GGBS), IS 383 (aggregates),
IS 9103 (admixtures). Editions not confirmed (C).

## Points to note

- **IS 10262 X factor:** X is 5.0 (M10, M15), 5.5 (M20, M25), 6.5 (M30 to M60).
  With the assumed s values, fck + 1.65s is always the higher one. X only governs
  when an established s is low, for example below 3.94 for M30 to M60.
- **Slump:** IS 456 Cl. 7.1 suggests 75-100 mm for pumped concrete. The 100-150 mm
  used here is a project specification, not an IS value.
- **Standard deviation and suppliers:** IS 456 Cl. 9.2.4.1(b) asks for a separate
  calculation when production changes significantly. This tracker pools by grade.
- **Small quantities:** a secondary copy of amended Table 11 gives different limits
  for up to 30 m3 with fewer than four samples. Not applied, because every grade in
  the simulated tower is far above 30 m3.
