-- Additive migration for Court HOLD sessions and multi-slot bookings.
-- Safe for existing data: legacy booking columns remain unchanged and hold_session_id is nullable.
USE soa_court_booking_db;

ALTER TABLE bookings
    ADD COLUMN hold_session_id VARCHAR(36) NULL,
    ADD COLUMN hold_session_status VARCHAR(20) NULL,
    ADD COLUMN create_idempotency_key VARCHAR(52) NULL,
    ADD UNIQUE KEY uq_bookings_hold_session_id (hold_session_id),
    ADD UNIQUE KEY uq_bookings_create_idempotency_key (create_idempotency_key);

CREATE TABLE booking_slots (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    slot_id BIGINT NOT NULL,
    venue_id BIGINT NOT NULL,
    court_id BIGINT NOT NULL,
    slot_date DATE NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    price_per_hour DECIMAL(12,2) NOT NULL,
    total_amount DECIMAL(12,2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    CONSTRAINT uq_booking_slot UNIQUE (booking_id, slot_id),
    CONSTRAINT fk_booking_slots_booking FOREIGN KEY (booking_id) REFERENCES bookings(id),
    INDEX ix_booking_slots_booking_id (booking_id),
    INDEX ix_booking_slots_slot_id (slot_id)
) ENGINE=InnoDB;
