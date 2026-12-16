# Drift detection across 100 simulated sites

SIMULATED DATA. Seeds 0 to 99; 0 skipped because a
planted problem could not be placed. k = 0.5, h = -4.0, not tuned.

| method | sites | detected_pct | before_table11_pct | detected_without_drift_pct | false_alarm_pct |
|---|---|---|---|---|---|
| 28D | 100 | 89 | 10 | 16 | 35 |
| 7D_PREDICTED | 100 | 92 | 59 | 29 | 64 |
| TABLE11 | 100 | 97 | - | 59 | - |

- detected_pct: sites where the method flags supplier C on a drifted pour.
- before_table11_pct: sites where it does so before any failed Table 11 group that
  holds a drifted result (or Table 11 never fails).
- detected_without_drift_pct: the same count on the clean twin, so how often it
  would have "detected" a drift that is not there.
- false_alarm_pct: share of the suppliers with no drift that signal at least once.
