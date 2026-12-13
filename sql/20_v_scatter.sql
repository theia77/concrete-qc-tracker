-- Scatter between the cubes of a sample (casting and testing) against scatter between
-- sample averages (batches), per supplier and grade.
CREATE VIEW v_scatter AS
WITH per AS (
    SELECT c.sample_id, COUNT(*) AS n, AVG(c.strength_mpa) AS mean,
           SUM(c.strength_mpa * c.strength_mpa) AS s2, SUM(c.strength_mpa) AS s1
    FROM cubes c WHERE c.age_days = 28 GROUP BY c.sample_id
),
x AS (
    SELECT r.supplier_id, r.grade, per.n, per.mean, MAX(per.s2 - per.s1 * per.s1 / per.n, 0) AS ss
    FROM per JOIN v_sample_results r ON r.sample_id = per.sample_id AND r.age_days = 28
    WHERE r.is_valid = 1
)
SELECT supplier_id, grade, COUNT(*) AS n_samples,
       sqrt(SUM(ss) / SUM(n - 1)) AS within_sample_sd_mpa,
       CASE WHEN COUNT(*) > 1
            THEN sqrt(MAX(SUM(mean * mean) - SUM(mean) * SUM(mean) / COUNT(*), 0) / (COUNT(*) - 1))
       END AS between_sample_sd_mpa
FROM x GROUP BY supplier_id, grade;
