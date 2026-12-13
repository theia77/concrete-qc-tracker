-- IS 456 Cl. 16.3: a failed group mean puts every placed batch of the grade from the
-- first to the last sample at risk; a failed individual result only its own batch.
CREATE VIEW v_affected_concrete AS
SELECT 'GROUP_MEAN_FAIL' AS reason, g.grade, g.group_no, d.pour_id, d.truck_id, d.volume_m3
FROM v_table11_groups g
JOIN mixes m ON m.grade = g.grade
JOIN pours p ON p.mix_id = m.mix_id
JOIN deliveries d ON d.pour_id = p.pour_id AND d.placed = 1
     AND d.arrival_time BETWEEN g.first_arrival AND g.last_arrival
WHERE g.mean_ok = 0
UNION ALL
SELECT 'INDIVIDUAL_FAIL', t.grade, t.group_no, t.pour_id, t.truck_id, d.volume_m3
FROM v_table11_members t
JOIN deliveries d ON d.truck_id = t.truck_id
WHERE t.individual_ok = 0;
