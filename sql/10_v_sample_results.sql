-- IS 456 Cl. 15.3 and 15.4: average of the cubes of a sample; invalid beyond the limit.
-- 1e-9 keeps a value that sits exactly on a limit from being lost to floating point.
CREATE VIEW v_sample_results AS
WITH per AS (
    SELECT sample_id, age_days, MIN(test_date) AS test_date, COUNT(*) AS n_cubes,
           AVG(strength_mpa) AS mean_mpa, MIN(strength_mpa) AS low, MAX(strength_mpa) AS high
    FROM cubes GROUP BY sample_id, age_days
),
judged AS (
    SELECT per.*, MAX(high - mean_mpa, mean_mpa - low) AS worst FROM per
)
SELECT j.sample_id, s.pour_id, s.truck_id, p.mix_id, m.grade, m.fck_mpa, p.supplier_id,
       p.element, p.floor, p.cast_date, d.arrival_time, j.age_days, j.test_date, j.n_cubes,
       j.mean_mpa, 100.0 * j.worst / j.mean_mpa AS max_dev_pct,
       CASE WHEN j.n_cubes <> (SELECT threshold FROM rules WHERE rule_id = 'CUBES_PER_SAMPLE')
                THEN 'INCOMPLETE'
            WHEN 100.0 * j.worst >
                 (SELECT threshold FROM rules WHERE rule_id = 'VALIDITY_MAX_DEV') * j.mean_mpa + 1e-9
                THEN 'INVALID'
            ELSE 'VALID' END AS status,
       CASE WHEN j.n_cubes = (SELECT threshold FROM rules WHERE rule_id = 'CUBES_PER_SAMPLE')
             AND 100.0 * j.worst <=
                 (SELECT threshold FROM rules WHERE rule_id = 'VALIDITY_MAX_DEV') * j.mean_mpa + 1e-9
            THEN 1 ELSE 0 END AS is_valid
FROM judged j
JOIN samples s ON s.sample_id = j.sample_id
JOIN pours p ON p.pour_id = s.pour_id
JOIN mixes m ON m.mix_id = p.mix_id
JOIN deliveries d ON d.truck_id = s.truck_id;
