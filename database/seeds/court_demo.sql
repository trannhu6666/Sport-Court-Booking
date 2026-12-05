-- Idempotent development catalogue and rolling schedule seed.
-- @demo_owner_one and @demo_owner_two are supplied by seed_demo.sh from Auth's
-- actual IDs; no cross-service database access or fixed user ID is assumed.

INSERT IGNORE INTO sports_categories (name, status) VALUES
    ('Badminton', 'ACTIVE'),
    ('Football', 'ACTIVE'),
    ('Tennis', 'ACTIVE'),
    ('Pickleball', 'ACTIVE'),
    ('Basketball', 'ACTIVE');

-- Keep the two existing named demo venues with the first demo Owner.
UPDATE venues
SET owner_id = @demo_owner_one, updated_at = CURRENT_TIMESTAMP
WHERE (id = 1 AND name = 'Saigon Sports Arena')
   OR (id = 2 AND name = 'Greenfield Sports Complex');

-- The two additional venues belong to the second demo Owner.
INSERT INTO venues (owner_id, name, status, address)
SELECT @demo_owner_two, 'Riverside Badminton Center', 'ACTIVE',
       '88 Binh Quoi, Binh Thanh District, Ho Chi Minh City'
WHERE NOT EXISTS (
    SELECT 1 FROM venues
    WHERE owner_id = @demo_owner_two AND name = 'Riverside Badminton Center'
);

INSERT INTO venues (owner_id, name, status, address)
SELECT @demo_owner_two, 'Riverside Tennis Complex', 'ACTIVE',
       '102 Binh Quoi, Binh Thanh District, Ho Chi Minh City'
WHERE NOT EXISTS (
    SELECT 1 FROM venues
    WHERE owner_id = @demo_owner_two AND name = 'Riverside Tennis Complex'
);

-- Add a second court to the existing football venue so every demo venue has
-- multiple courts. Natural-key existence checks keep sequential runs idempotent.
INSERT INTO courts (venue_id, sport_category_id, name, price_per_hour, status)
SELECT v.id, s.id, 'Football Pitch 5v5 Court 2', 300000.00, 'ACTIVE'
FROM venues v
JOIN sports_categories s ON s.name = 'Football'
WHERE v.id = 2 AND v.name = 'Greenfield Sports Complex'
  AND v.owner_id = @demo_owner_one
  AND NOT EXISTS (
      SELECT 1 FROM courts c
      WHERE c.venue_id = v.id AND c.name = 'Football Pitch 5v5 Court 2'
  );

INSERT INTO courts (venue_id, sport_category_id, name, price_per_hour, status)
SELECT v.id, s.id, 'Badminton Court A', 140000.00, 'ACTIVE'
FROM venues v
JOIN sports_categories s ON s.name = 'Badminton'
WHERE v.owner_id = @demo_owner_two AND v.name = 'Riverside Badminton Center'
  AND NOT EXISTS (SELECT 1 FROM courts c WHERE c.venue_id = v.id AND c.name = 'Badminton Court A');

INSERT INTO courts (venue_id, sport_category_id, name, price_per_hour, status)
SELECT v.id, s.id, 'Tennis Court A', 220000.00, 'ACTIVE'
FROM venues v
JOIN sports_categories s ON s.name = 'Tennis'
WHERE v.owner_id = @demo_owner_two AND v.name = 'Riverside Badminton Center'
  AND NOT EXISTS (SELECT 1 FROM courts c WHERE c.venue_id = v.id AND c.name = 'Tennis Court A');

INSERT INTO courts (venue_id, sport_category_id, name, price_per_hour, status)
SELECT v.id, s.id, 'Pickleball Court A', 160000.00, 'ACTIVE'
FROM venues v
JOIN sports_categories s ON s.name = 'Pickleball'
WHERE v.owner_id = @demo_owner_two AND v.name = 'Riverside Tennis Complex'
  AND NOT EXISTS (SELECT 1 FROM courts c WHERE c.venue_id = v.id AND c.name = 'Pickleball Court A');

INSERT INTO courts (venue_id, sport_category_id, name, price_per_hour, status)
SELECT v.id, s.id, 'Basketball Court A', 250000.00, 'ACTIVE'
FROM venues v
JOIN sports_categories s ON s.name = 'Basketball'
WHERE v.owner_id = @demo_owner_two AND v.name = 'Riverside Tennis Complex'
  AND NOT EXISTS (SELECT 1 FROM courts c WHERE c.venue_id = v.id AND c.name = 'Basketball Court A');

-- Thirty-day rolling HCMC schedule, eight one-hour timeslots per court/day.
-- Existing intervals are never modified; any overlapping slot prevents insert.
INSERT INTO time_slots (court_id, slot_date, start_time, end_time, status, version)
WITH RECURSIVE demo_days (slot_date, day_index) AS (
    SELECT DATE(UTC_TIMESTAMP() + INTERVAL 7 HOUR), 0
    UNION ALL
    SELECT DATE_ADD(slot_date, INTERVAL 1 DAY), day_index + 1
    FROM demo_days
    WHERE day_index < 29
), demo_times (start_time) AS (
    SELECT TIME('08:00:00') UNION ALL
    SELECT TIME('09:00:00') UNION ALL
    SELECT TIME('10:00:00') UNION ALL
    SELECT TIME('11:00:00') UNION ALL
    SELECT TIME('12:00:00') UNION ALL
    SELECT TIME('13:00:00') UNION ALL
    SELECT TIME('14:00:00') UNION ALL
    SELECT TIME('15:00:00')
)
SELECT c.id, d.slot_date, t.start_time, ADDTIME(t.start_time, '01:00:00'), 'AVAILABLE', 1
FROM venues v
JOIN courts c ON c.venue_id = v.id AND c.status = 'ACTIVE'
CROSS JOIN demo_days d
CROSS JOIN demo_times t
WHERE v.status = 'ACTIVE'
  AND ((v.owner_id = @demo_owner_one AND v.name IN ('Saigon Sports Arena', 'Greenfield Sports Complex'))
    OR (v.owner_id = @demo_owner_two AND v.name IN ('Riverside Badminton Center', 'Riverside Tennis Complex')))
  AND TIMESTAMP(d.slot_date, t.start_time) > (UTC_TIMESTAMP() + INTERVAL 7 HOUR)
  AND NOT EXISTS (
      SELECT 1 FROM time_slots existing
      WHERE existing.court_id = c.id
        AND existing.slot_date = d.slot_date
        AND existing.start_time < ADDTIME(t.start_time, '01:00:00')
        AND existing.end_time > t.start_time
  );


-- Historical slots reserved for completed demo bookings and review eligibility.
-- Kept outside the rolling future schedule; safe to re-run.
INSERT INTO time_slots (court_id, slot_date, start_time, end_time, status, version)
SELECT c.id, '2026-11-15', '09:00:00', '10:00:00', 'BOOKED', 1
FROM venues v JOIN courts c ON c.venue_id=v.id
WHERE ((v.name='Saigon Sports Arena' AND c.name IN ('Badminton Court 1','Badminton Court 2','Pickleball Court 1'))
    OR (v.name='Greenfield Sports Complex' AND c.name='Football Pitch 5v5'))
AND NOT EXISTS (
    SELECT 1 FROM time_slots existing
    WHERE existing.court_id=c.id AND existing.slot_date='2026-11-15'
      AND existing.start_time='09:00:00' AND existing.end_time='10:00:00'
);
