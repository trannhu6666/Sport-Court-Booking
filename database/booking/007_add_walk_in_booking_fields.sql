USE soa_court_booking_db;

ALTER TABLE bookings
    MODIFY COLUMN customer_id BIGINT NULL,
    ADD COLUMN guest_name VARCHAR(120) NULL AFTER customer_email,
    ADD COLUMN guest_phone VARCHAR(32) NULL AFTER guest_name,
    ADD COLUMN guest_email VARCHAR(255) NULL AFTER guest_phone,
    ADD COLUMN hold_owner_id BIGINT NULL AFTER hold_session_id;
