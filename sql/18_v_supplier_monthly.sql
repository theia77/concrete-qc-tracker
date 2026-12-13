-- Valid 28-day results by casting month. Grades differ, so the margin over the target
-- mean is the figure that can be compared between suppliers.
CREATE VIEW v_supplier_monthly AS
WITH x AS (
    SELECT r.supplier_id, substr(r.cast_date, 1, 7) AS month, r.mean_mpa,
           r.mean_mpa - m.target_mean_mpa AS margin, r.mean_mpa < r.fck_mpa AS below_fck
    FROM v_sample_results r JOIN mixes m ON m.mix_id = r.mix_id
    WHERE r.age_days = 28 AND r.is_valid = 1
)
SELECT supplier_id, month, COUNT(*) AS n_results, AVG(mean_mpa) AS mean_mpa,
       AVG(margin) AS mean_minus_target_mpa,
       CASE WHEN COUNT(*) > 1
            THEN sqrt(MAX(SUM(margin * margin) - SUM(margin) * SUM(margin) / COUNT(*), 0)
                      / (COUNT(*) - 1)) END AS sd_of_margin_mpa,
       100.0 * SUM(below_fck) / COUNT(*) AS pct_below_fck
FROM x GROUP BY supplier_id, month;
