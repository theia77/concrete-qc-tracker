# Indian Standards used by this tracker

Checked on 2026-12-23 (IS 456 Amendment 3 on 2026-12-26). How each entry was checked:

- **A**: the clause was read in the text of the BIS document. The copies are public
  ones (Internet Archive, law.resource.org and engineering sites), not bought from BIS.
- **C**: not read; title or edition only.

Before quoting a value in a contract or a report, confirm it on the BIS portal
(standards.bis.gov.in), including any amendment issued after June 2024.

## IS 456:2000 and its amendments

| Amendment | Effect on this tracker | Read |
|---|---|---|
| 1 (June 2001) | Table 11 col. 3; "four non-overlapping consecutive" in Cl. 16.1; Cl. 7.1 slump table | yes (poor scan) |
| 2 (September 2005) | none found | yes (poor scan) |
| 3 (August 2007) | Table 11, M20 and above: fck + 4 became fck + 3 and fck - 4 became fck - 3. Amendment 4 then replaced the table. Nothing else in it affects a rule here | yes |
| 4 (May 2013) | **Table 11 and Table 8 replaced** | yes |
| 5 (July 2019) | none on acceptance; new formwork striking table | yes |
| 6 (June 2024) | **Cl. 17.3 replaced, Cl. 17.5 deleted**: cores are now required when cube results raise doubt | yes |

No published successor to IS 456:2000 was found in a web search on 2026-12-23. A revision
is in preparation.

## Clauses that drive a rule

| Code | Clause | What it says | Check |
|---|---|---|---|
| IS 456:2000 | 9.2.4.1 | Established standard deviation needs at least 30 results, separately per grade | A |
| IS 456:2000, Amd. 4 | Table 8 | Assumed s: 3.5 (M10, M15), 4.0 (M20, M25), 5.0 (M30 to M60); add 1 for weaker site control | A |
| IS 456:2000 | 15.1.1 | 7-day tests are optional; the 28-day strength alone decides acceptance | A |
| IS 456:2000 | 15.2.2 | Samples: 1-5 m3: 1; 6-15: 2; 16-30: 3; 31-50: 4; then one more per 50 m3 or part. At least one per shift | A |
| IS 456:2000 | 15.3, 15.4 | 3 specimens per sample; invalid if one varies more than 15% from the average | A |
| IS 456:2000, Amd. 1 | 16.1 | The mean of each group of 4 non-overlapping consecutive results and every individual result must comply | A |
| IS 456:2000, Amd. 4 | Table 11 | Mean >= fck + 0.825s (rounded to 0.5) or fck + 3, whichever is greater; individual >= fck - 3 (M15 and above) | A |
| IS 456:2000 | 16.3, 16.4 | A failed group represents all batches from its first to last sample; a failed result only its own batch. The parts affected must be investigated | A |
| IS 456:2000, Amd. 6 | 17.3 | In case of doubt from cube results, core tests shall be carried out; a load test may be added | A |
| IS 456:2000 | 17.4 | At least 3 cores; average equivalent cube strength >= 85% of the specified strength, none below 75% | A |
| IS 456:2000 | Table 5 | Maximum free water-cement ratio, reinforced: 0.55, 0.50, 0.45, 0.45, 0.40 (mild to extreme) | A |
| IS 10262:2019 | 4.2, Table 1 | Target mean = higher of fck + 1.65s and fck + X; X = 5.0 (M10, M15), 5.5 (M20, M25), 6.5 (M30 to M60) | A |
| IS 516 (Part 1/Sec 1):2021 | compressive strength | Average of 3 cubes, each within 15%; reported to the nearest 0.5 MPa | A |
| IS 516 (Part 4):2018 | 8.4 | Cores: at least 3; l/d factor F = 0.11N + 0.78; equivalent cube strength = 5/4 x corrected cylinder strength | A |
| IS 516 (Part 5/Sec 1):2018 | - | Ultrasonic pulse velocity test | A |
| IS 516 (Part 5/Sec 4):2020 | 8 | Rebound hammer: up to 25% error; must be used together with UPV | A |
| IS 1199 (Part 1):2018 | - | Sampling of fresh concrete | A |
| IS 1199 (Part 2):2018 | 4.3 | Slump test, valid from 10 to 210 mm, read to the nearest 5 mm | A |
| IS 4926:2003 | 6.1, 6.2.1 | Ready-mix is sampled at discharge. Slump tolerance +/-25 mm or 1/3 of the specified value, whichever is less | A |

Material codes, for context only (editions from IS 456 Amendment 5): IS 269:2015 (cement),
IS 383:2016 (aggregates), IS 3812 (Part 1):2013 (fly ash), IS 16714:2018 (GGBS). C.

## Questions likely to be asked

- **Why fck - 3 and not fck - 4?** The 2000 text had fck + 4 / fck - 4 for M20 and above.
  Amendment 3 (August 2007) changed both to 3. Amendment 4 (May 2013) then replaced the
  table with one rule for M15 and above, keeping the 3.
- **Why is M30's group limit 34 and not 34.125?** 0.825 x 5.0 = 4.125, which the table
  rounds to the nearest 0.5: 4.0.
- **When does X govern the target mean?** Only when s is low, below 3.94 for M30 to M60
  (6.5 / 1.65). With the assumed s, fck + 1.65s is always higher.
- **Why is Table 11 Note 2 not used?** It sets fck + 4 (mean) and fck - 2 (individual) for
  quantities up to 30 m3 with fewer than 4 samples. I read "quantity" as the grade's
  quantity in the work, as in Cl. 15.2.2, and each grade here is far above 30 m3. Read pour
  by pour instead, it would apply to 18 column pours with tested results. The three with a
  failed individual result still fail. P0042 and P0044, now INVESTIGATE because of a failed
  group mean, would pass. The project specification should say which reading applies.
- **IS 456 and IS 516 differ on scattered cubes.** IS 456 Cl. 15.4 makes the sample
  invalid. IS 516 (Part 1/Sec 1):2021 asks for a repeat test and, with no further sample,
  lets the average of the two closest values be taken. The tracker follows IS 456, the
  acceptance code, and holds the pour for a decision.
- **Rounding.** IS 516 reports strength to 0.5 MPa and the tracker keeps more digits.
  Rounding changes no Table 11 verdict in this data (`tests/test_is_code_values.py`).
- **Is there a 7-day strength in IS 456?** Not for acceptance. Cl. 11.3.1.1 (Amendment 5)
  gives 60% of the specified strength at 7 days, only for striking formwork early with
  blended cements or mineral admixtures. The 55.13% line here is my own early warning.
- **Slump of 100-150 mm.** IS 456 Cl. 7.1 suggests 75-100 mm for pumped concrete. This
  project specifies 125 mm, and IS 4926 allows +/-25 mm on it.
- **Sampling of ready-mix.** IS 4926 Cl. 6.3 asks the producer for one sample per 50 m3 or
  50 batches. The site checks here use IS 456 Cl. 15.2.2, which asks for more on small pours.
- **Standard deviation and suppliers.** Cl. 9.2.4.1(b) asks for a separate calculation
  when production changes significantly. This tracker pools by grade across suppliers.
- **The 60 m3 limit in Cl. 16.3** applies only where the rate of sampling is not specified.
  Here it is, so it is not used.
