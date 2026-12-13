-- How the 7-day warning did against 28-day outcomes, on two definitions of "failed".
CREATE VIEW v_warning_outcomes AS
SELECT w.sample_id, w.pour_id, w.is_warning, v.verdict,
       1 - t.individual_ok AS below_individual_limit
FROM v_7day_warning w
LEFT JOIN v_table11_members t ON t.sample_id = w.sample_id
LEFT JOIN v_sample_verdicts v ON v.sample_id = w.sample_id;

CREATE VIEW v_warning_scorecard AS
WITH judged AS (
    SELECT 'own result below fck - 3' AS basis, is_warning, below_individual_limit AS failed
    FROM v_warning_outcomes
    UNION ALL
    SELECT 'sample in a failed Table 11 check', is_warning,
           CASE verdict WHEN 'FAIL' THEN 1 WHEN 'PASS' THEN 0 END
    FROM v_warning_outcomes
)
SELECT basis,
       CASE WHEN failed IS NULL THEN 'no verdict yet'
            WHEN is_warning AND failed THEN 'caught'
            WHEN is_warning THEN 'false alarm'
            WHEN failed THEN 'missed'
            ELSE 'quiet and passed' END AS outcome,
       COUNT(*) AS samples
FROM judged GROUP BY basis, outcome;
