-- Durable, idempotent Owner overdue notifications and operational issue reports.
USE soa_court_booking_db;

CREATE TABLE owner_booking_notifications (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    owner_id BIGINT NOT NULL,
    notification_type VARCHAR(40) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_owner_booking_notification UNIQUE (booking_id, notification_type),
    CONSTRAINT fk_owner_booking_notifications_booking FOREIGN KEY (booking_id) REFERENCES bookings(id),
    INDEX ix_owner_booking_notifications_owner_created (owner_id, created_at),
    INDEX ix_owner_booking_notifications_booking (booking_id)
) ENGINE=InnoDB;

CREATE TABLE owner_booking_issues (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    owner_id BIGINT NOT NULL,
    issue_type VARCHAR(40) NOT NULL,
    description TEXT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_owner_booking_issues_booking FOREIGN KEY (booking_id) REFERENCES bookings(id),
    INDEX ix_owner_booking_issues_booking (booking_id),
    INDEX ix_owner_booking_issues_owner (owner_id)
) ENGINE=InnoDB;
