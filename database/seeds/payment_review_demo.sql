-- Successful demo payments corresponding to the completed demo bookings.
USE soa_court_payment_db;
INSERT INTO payments (payment_code,booking_id,customer_id,amount,method,status,idempotency_key,paid_at,created_at,updated_at) VALUES
('PAY-DEMO-REVIEW-001',@booking_one,@customer_one,120000.00,'MOCK','SUCCESS','demo-payment-review-001','2026-11-14 10:00:00','2026-11-14 09:59:00','2026-11-14 10:00:00'),
('PAY-DEMO-REVIEW-002',@booking_two,@customer_two,120000.00,'MOCK','SUCCESS','demo-payment-review-002','2026-11-14 11:00:00','2026-11-14 10:59:00','2026-11-14 11:00:00'),
('PAY-DEMO-REVIEW-003',@booking_three,@customer_three,150000.00,'MOCK','SUCCESS','demo-payment-review-003','2026-11-14 12:00:00','2026-11-14 11:59:00','2026-11-14 12:00:00'),
('PAY-DEMO-REVIEW-004',@booking_four,@customer_one,300000.00,'MOCK','SUCCESS','demo-payment-review-004','2026-11-14 13:00:00','2026-11-14 12:59:00','2026-11-14 13:00:00')
ON DUPLICATE KEY UPDATE customer_id=VALUES(customer_id),amount=VALUES(amount),
 method='MOCK',status='SUCCESS',paid_at=VALUES(paid_at),updated_at=VALUES(updated_at);
