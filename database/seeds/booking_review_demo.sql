-- Development-only completed demo bookings. IDs are resolved from live demo seed data.
USE soa_court_booking_db;

INSERT INTO bookings (
 booking_code, customer_id, customer_email, venue_id, court_id, slot_id, hold_id,
 start_time, end_time, total_amount, status, hold_expires_at, paid_at, confirmed_at,
 checked_in_at, completed_at, created_at, updated_at
) VALUES
('DEMO-REVIEW-001',@customer_one,'customer@courtbook.com',@venue_one,@court_one,@slot_one,'DEMO-REVIEW-001','2026-11-15 09:00:00','2026-11-15 10:00:00',120000,'COMPLETED','2026-11-15 08:50:00','2026-11-14 10:00:00','2026-11-14 10:00:00','2026-11-15 08:50:00','2026-11-15 10:05:00','2026-11-14 09:50:00','2026-11-15 10:05:00'),
('DEMO-REVIEW-002',@customer_two,'customer2@courtbook.com',@venue_two,@court_two,@slot_two,'DEMO-REVIEW-002','2026-11-15 09:00:00','2026-11-15 10:00:00',120000,'COMPLETED','2026-11-15 08:50:00','2026-11-14 11:00:00','2026-11-14 11:00:00','2026-11-15 08:52:00','2026-11-15 10:03:00','2026-11-14 10:50:00','2026-11-15 10:03:00'),
('DEMO-REVIEW-003',@customer_three,'customer3@courtbook.com',@venue_three,@court_three,@slot_three,'DEMO-REVIEW-003','2026-11-15 09:00:00','2026-11-15 10:00:00',150000,'COMPLETED','2026-11-15 08:50:00','2026-11-14 12:00:00','2026-11-14 12:00:00','2026-11-15 08:55:00','2026-11-15 10:08:00','2026-11-14 11:50:00','2026-11-15 10:08:00'),
('DEMO-REVIEW-004',@customer_one,'customer@courtbook.com',@venue_four,@court_four,@slot_four,'DEMO-REVIEW-004','2026-11-15 09:00:00','2026-11-15 10:00:00',300000,'COMPLETED','2026-11-15 08:50:00','2026-11-14 13:00:00','2026-11-14 13:00:00','2026-11-15 08:57:00','2026-11-15 10:10:00','2026-11-14 12:50:00','2026-11-15 10:10:00')
ON DUPLICATE KEY UPDATE
 customer_id=VALUES(customer_id),customer_email=VALUES(customer_email),venue_id=VALUES(venue_id),
 court_id=VALUES(court_id),slot_id=VALUES(slot_id),start_time=VALUES(start_time),end_time=VALUES(end_time),
 total_amount=VALUES(total_amount),status='COMPLETED',paid_at=VALUES(paid_at),
 confirmed_at=VALUES(confirmed_at),checked_in_at=VALUES(checked_in_at),
 completed_at=VALUES(completed_at),updated_at=VALUES(updated_at);

INSERT INTO booking_slots (booking_id,slot_id,venue_id,court_id,slot_date,start_time,end_time,price_per_hour,total_amount,status)
SELECT b.id,x.slot_id,x.venue_id,x.court_id,'2026-11-15','2026-11-15 09:00:00','2026-11-15 10:00:00',x.amount,x.amount,'CONFIRMED'
FROM (
 SELECT 'DEMO-REVIEW-001' booking_code,@slot_one slot_id,@venue_one venue_id,@court_one court_id,120000.00 amount
 UNION ALL SELECT 'DEMO-REVIEW-002',@slot_two,@venue_two,@court_two,120000.00
 UNION ALL SELECT 'DEMO-REVIEW-003',@slot_three,@venue_three,@court_three,150000.00
 UNION ALL SELECT 'DEMO-REVIEW-004',@slot_four,@venue_four,@court_four,300000.00
) x JOIN bookings b ON b.booking_code=x.booking_code
ON DUPLICATE KEY UPDATE slot_id=VALUES(slot_id),venue_id=VALUES(venue_id),court_id=VALUES(court_id),
 slot_date=VALUES(slot_date),start_time=VALUES(start_time),end_time=VALUES(end_time),
 price_per_hour=VALUES(price_per_hour),total_amount=VALUES(total_amount),status='CONFIRMED';
