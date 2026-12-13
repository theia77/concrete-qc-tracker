-- IS 456 Cl. 9.2.4: the standard deviation as it stands today, per grade.
CREATE VIEW v_sd_used AS
WITH stats AS (
    SELECT grade, COUNT(*) AS n, SUM(mean_mpa) AS s1, SUM(mean_mpa * mean_mpa) AS s2
    FROM v_sample_results WHERE age_days = 28 AND is_valid = 1 GROUP BY grade
)
SELECT m.grade, COALESCE(st.n, 0) AS n_results,
       m.assumed_sd_mpa,
       CASE WHEN st.n >= (SELECT threshold FROM rules WHERE rule_id = 'SD_MIN_RESULTS')
            THEN sqrt(MAX(st.s2 - st.s1 * st.s1 / st.n, 0) / (st.n - 1))
            ELSE m.assumed_sd_mpa END AS sd_mpa,
       CASE WHEN st.n >= (SELECT threshold FROM rules WHERE rule_id = 'SD_MIN_RESULTS')
            THEN 'established' ELSE 'assumed' END AS sd_source
FROM mixes m LEFT JOIN stats st ON st.grade = m.grade;
