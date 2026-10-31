-- Additive durable outbox for Payment -> Booking result synchronization.
USE soa_court_payment_db;

CREATE TABLE IF NOT EXISTS payment_notifications (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    payment_id BIGINT NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    attempts INT NOT NULL DEFAULT 0,
    last_error VARCHAR(255) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_payment_notification_payment FOREIGN KEY (payment_id) REFERENCES payments(id)
) ENGINE=InnoDB;
