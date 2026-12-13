-- IS 456 Cl. 16.1 and Table 11. Valid 28-day results of a grade in date order, in
-- non-overlapping groups. Each group uses the standard deviation known when it closed:
-- all results up to its last one, or Table 8 while there are fewer than 30.
CREATE VIEW v_table11_members AS
WITH ordered AS (
    SELECT r.*, m.assumed_sd_mpa,
           ROW_NUMBER() OVER w AS rn,
           SUM(r.mean_mpa) OVER w AS s1,
           SUM(r.mean_mpa * r.mean_mpa) OVER w AS s2
    FROM v_sample_results r
    JOIN mixes m ON m.mix_id = r.mix_id
    WHERE r.age_days = 28 AND r.is_valid = 1
    WINDOW w AS (PARTITION BY r.grade ORDER BY r.test_date, r.arrival_time, r.sample_id)
)
SELECT sample_id, pour_id, truck_id, grade, fck_mpa, supplier_id, test_date, arrival_time,
       mean_mpa, rn, assumed_sd_mpa, s1, s2,
       (rn - 1) / CAST((SELECT threshold FROM rules WHERE rule_id = 'T11_GROUP_SIZE') AS INTEGER) + 1
           AS group_no,
       mean_mpa >= fck_mpa - (SELECT threshold FROM rules WHERE rule_id = 'T11_INDIVIDUAL_MARGIN') - 1e-9
           AS individual_ok
FROM ordered;

CREATE VIEW v_table11_groups AS
WITH grouped AS (
    SELECT grade, group_no, fck_mpa, assumed_sd_mpa, COUNT(*) AS n_results,
           AVG(mean_mpa) AS group_mean_mpa, MIN(individual_ok) AS all_individual_ok,
           MIN(arrival_time) AS first_arrival, MAX(arrival_time) AS last_arrival,
           MAX(rn) AS last_rn
    FROM v_table11_members GROUP BY grade, group_no
),
with_sd AS (
    SELECT g.*,
           CASE WHEN g.last_rn >= (SELECT threshold FROM rules WHERE rule_id = 'SD_MIN_RESULTS')
                THEN sqrt(MAX(m.s2 - m.s1 * m.s1 / m.rn, 0) / (m.rn - 1))
                ELSE g.assumed_sd_mpa END AS sd_mpa,
           CASE WHEN g.last_rn >= (SELECT threshold FROM rules WHERE rule_id = 'SD_MIN_RESULTS')
                THEN 'established' ELSE 'assumed' END AS sd_source
    FROM grouped g
    JOIN v_table11_members m ON m.grade = g.grade AND m.rn = g.last_rn
),
with_need AS (
    SELECT w.*,
           w.fck_mpa + MAX(
               CAST((SELECT threshold FROM rules WHERE rule_id = 'T11_SD_FACTOR') * w.sd_mpa
                    / (SELECT threshold FROM rules WHERE rule_id = 'T11_ROUND_TO') + 0.5 + 1e-9
                    AS INTEGER) * (SELECT threshold FROM rules WHERE rule_id = 'T11_ROUND_TO'),
               (SELECT threshold FROM rules WHERE rule_id = 'T11_MEAN_MARGIN')) AS required_mean_mpa
    FROM with_sd w
),
checked AS (
    SELECT n.*,
           CASE WHEN n.n_results = (SELECT threshold FROM rules WHERE rule_id = 'T11_GROUP_SIZE')
                THEN n.group_mean_mpa >= n.required_mean_mpa - 1e-9 END AS mean_ok
    FROM with_need n
)
SELECT grade, group_no, n_results, fck_mpa, group_mean_mpa, sd_mpa, sd_source,
       required_mean_mpa, mean_ok, all_individual_ok, first_arrival, last_arrival,
       CASE WHEN mean_ok IS NULL THEN 'PENDING'
            WHEN mean_ok AND all_individual_ok THEN 'PASS'
            ELSE 'FAIL' END AS status
FROM checked;
