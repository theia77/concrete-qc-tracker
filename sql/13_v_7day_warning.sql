-- OWN RULE, never an acceptance rule (IS 456 Cl. 15.1.1: the 28-day result decides).
-- Line = fck x R7_P10: what a slow (10th percentile) OPC mix that only just reaches
-- fck at 28 days would show at 7 days.
CREATE VIEW v_7day_warning AS
SELECT r.sample_id, r.pour_id, r.truck_id, r.grade, r.fck_mpa, r.supplier_id, r.test_date,
       r.mean_mpa AS mean_7d_mpa,
       m.target_mean_mpa * (SELECT threshold FROM rules WHERE rule_id = 'R7_MEDIAN') AS expected_7d_mpa,
       r.fck_mpa * (SELECT threshold FROM rules WHERE rule_id = 'R7_P10') AS warning_line_mpa,
       r.mean_mpa < r.fck_mpa * (SELECT threshold FROM rules WHERE rule_id = 'R7_P10') - 1e-9
           AS is_warning
FROM v_sample_results r
JOIN mixes m ON m.mix_id = r.mix_id
WHERE r.age_days = 7;
