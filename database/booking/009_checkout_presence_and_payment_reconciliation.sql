-- Checkout tab presence and VNPay handoff/reconciliation state.
-- Additive migration; existing booking and payment records are preserved.
USE soa_court_booking_db;

ALTER TABLE bookings
    ADD COLUMN payment_handoff_active TINYINT(1) NOT NULL DEFAULT 0,
    ADD COLUMN payment_failed_at DATETIME NULL;

CREATE TABLE checkout_tab_presence (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    tab_id VARCHAR(80) NOT NULL,
    last_seen_at DATETIME NOT NULL,
    left_at DATETIME NULL,
    CONSTRAINT uq_checkout_tab_booking_tab UNIQUE (booking_id, tab_id),
    CONSTRAINT fk_checkout_tab_booking FOREIGN KEY (booking_id) REFERENCES bookings(id),
    INDEX ix_checkout_tab_booking_activity (booking_id, left_at, last_seen_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
