-- IS 456 Cl. 15.2.2: required against actual samples. A fractional volume falls in the
-- next band up; CAST(x - 1e-9) + 1 is "x rounded up" for positive x.
CREATE VIEW v_sampling_check AS
WITH top AS (
    SELECT max_volume_m3 AS volume, samples FROM sampling_bands ORDER BY max_volume_m3 DESC LIMIT 1
),
need AS (
    SELECT p.pour_id, p.cast_date, p.element, p.floor, p.volume_m3,
           COALESCE(
               (SELECT b.samples FROM sampling_bands b WHERE p.volume_m3 <= b.max_volume_m3
                ORDER BY b.max_volume_m3 LIMIT 1),
               top.samples + CAST((p.volume_m3 - top.volume) /
                   (SELECT threshold FROM rules WHERE rule_id = 'SAMPLING_EXTRA_STEP') - 1e-9
                   AS INTEGER) + 1
           ) AS required_samples
    FROM pours p CROSS JOIN top
)
SELECT n.*, COUNT(s.sample_id) AS actual_samples,
       COUNT(s.sample_id) < n.required_samples AS is_short
FROM need n LEFT JOIN samples s ON s.pour_id = n.pour_id
GROUP BY n.pour_id;
