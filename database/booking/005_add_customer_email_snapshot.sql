-- Add a nullable snapshot from the verified JWT email claim for confirmation mail.
-- Preflight the column before applying; this additive migration never deletes data.
USE soa_court_booking_db;

ALTER TABLE bookings
    ADD COLUMN customer_email VARCHAR(255) NULL,
    ADD COLUMN court_name VARCHAR(150) NULL;
