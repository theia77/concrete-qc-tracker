-- OWN classification built on the rules above: INVESTIGATE beats HOLD, which beats
-- ACCEPT / PENDING_28D. Same logic as rules.pour_status (the tests compare them).
CREATE VIEW v_sample_verdicts AS
SELECT s.sample_id, s.pour_id,
       CASE WHEN t.sample_id IS NULL THEN 'PENDING'
            WHEN t.individual_ok = 0 OR g.mean_ok = 0 THEN 'FAIL'
            WHEN g.mean_ok IS NULL THEN 'PENDING'
            ELSE 'PASS' END AS verdict,
       t.sample_id IS NOT NULL AND g.mean_ok IS NULL AS group_incomplete
FROM samples s
LEFT JOIN v_table11_members t ON t.sample_id = s.sample_id
LEFT JOIN v_table11_groups g ON g.grade = t.grade AND g.group_no = t.group_no
-- an invalid or incomplete 28-day sample has no verdict; it holds the pour instead
WHERE NOT EXISTS (SELECT 1 FROM v_sample_results r
                  WHERE r.sample_id = s.sample_id AND r.age_days = 28 AND r.is_valid = 0);

CREATE VIEW v_pour_reasons AS
SELECT DISTINCT pour_id, reason FROM v_affected_concrete
UNION
SELECT pour_id, 'EARLY_WARNING_7D' FROM v_7day_warning WHERE is_warning = 1
UNION
SELECT pour_id, 'SLUMP_PLACED' FROM v_slump_check WHERE slump_status = 'HOLD'
UNION
SELECT pour_id, 'INVALID_SAMPLE' FROM v_sample_results WHERE age_days = 28 AND status = 'INVALID'
UNION
SELECT pour_id, 'INCOMPLETE_SAMPLE' FROM v_sample_results WHERE age_days = 28 AND status = 'INCOMPLETE'
UNION
SELECT pour_id, 'UNDER_SAMPLED' FROM v_sampling_check WHERE is_short = 1
UNION
SELECT pour_id, 'GROUP_INCOMPLETE' FROM v_sample_verdicts WHERE group_incomplete = 1;

CREATE VIEW v_pour_status AS
WITH verdicts AS (
    SELECT pour_id, SUM(verdict = 'PASS') AS n_pass, SUM(verdict = 'FAIL') AS n_fail,
           SUM(verdict = 'PENDING') AS n_pending
    FROM v_sample_verdicts GROUP BY pour_id
),
flags AS (
    SELECT pour_id,
           group_concat(reason, ',' ORDER BY reason) AS reason_codes,
           MAX(reason IN ('GROUP_MEAN_FAIL', 'INDIVIDUAL_FAIL')) AS has_fail,
           MAX(reason IN ('SLUMP_PLACED', 'INVALID_SAMPLE', 'INCOMPLETE_SAMPLE', 'UNDER_SAMPLED'))
               AS has_hold,
           MAX(reason = 'EARLY_WARNING_7D') AS has_warning
    FROM v_pour_reasons GROUP BY pour_id
),
base AS (
    SELECT p.pour_id, p.cast_date, p.floor, p.element, p.mix_id, p.supplier_id, p.volume_m3,
           p.is_simulated, COALESCE(v.n_pass, 0) AS n_pass, COALESCE(v.n_fail, 0) AS n_fail,
           COALESCE(v.n_pending, 0) AS n_pending, f.reason_codes,
           COALESCE(f.has_fail, 0) AS has_fail, COALESCE(f.has_hold, 0) AS has_hold,
           COALESCE(f.has_warning, 0) AS has_warning,
           COALESCE(v.n_pass > 0 AND v.n_fail = 0 AND v.n_pending = 0, 0) AS passed
    FROM pours p
    LEFT JOIN verdicts v ON v.pour_id = p.pour_id
    LEFT JOIN flags f ON f.pour_id = p.pour_id
),
decided AS (
    SELECT base.*,
           CASE WHEN has_fail THEN 'INVESTIGATE'
                -- OWN RULE: a full 28-day pass releases a hold caused by the 7-day warning
                WHEN has_hold OR (has_warning AND NOT passed) THEN 'HOLD'
                WHEN passed THEN 'ACCEPT'
                ELSE 'PENDING_28D' END AS status
    FROM base
)
SELECT d.pour_id, d.cast_date, d.floor, d.element, d.mix_id, d.supplier_id, d.volume_m3,
       d.is_simulated, d.status, d.reason_codes, d.n_pass, d.n_fail, d.n_pending,
       a.action AS recommended_action
FROM decided d LEFT JOIN actions a ON a.status = d.status;
