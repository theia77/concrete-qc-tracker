-- Project specification (OWN RULE) with the IS 4926 Cl. 6.2.1 tolerance, measured at
-- discharge (IS 1199 Part 2).
CREATE VIEW v_slump_check AS
SELECT d.truck_id, d.pour_id, d.arrival_time, d.slump_mm, d.placed,
       m.slump_min_mm, m.slump_max_mm,
       CASE WHEN d.slump_mm BETWEEN m.slump_min_mm AND m.slump_max_mm THEN 'IN_RANGE'
            WHEN d.placed = 1 THEN 'HOLD'
            ELSE 'REJECT_TRUCK' END AS slump_status
FROM deliveries d
JOIN pours p ON p.pour_id = d.pour_id
JOIN mixes m ON m.mix_id = p.mix_id;
