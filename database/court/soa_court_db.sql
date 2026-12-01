CREATE TABLE IF NOT EXISTS sports_categories (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS venues (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    owner_id BIGINT NOT NULL,
    name VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    address VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_venues_owner_id (owner_id)
);

CREATE TABLE IF NOT EXISTS courts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    venue_id BIGINT NOT NULL,
    sport_category_id BIGINT NOT NULL,
    name VARCHAR(50) NOT NULL,
    price_per_hour DECIMAL(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    CONSTRAINT fk_courts_venue FOREIGN KEY (venue_id) REFERENCES venues(id) ON DELETE CASCADE,
    CONSTRAINT fk_courts_sport FOREIGN KEY (sport_category_id) REFERENCES sports_categories(id),
    INDEX idx_courts_venue_id (venue_id),
    INDEX idx_courts_sport_id (sport_category_id)
);

CREATE TABLE IF NOT EXISTS court_media (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    court_id BIGINT NOT NULL,
    media_url VARCHAR(255) NOT NULL,
    media_type VARCHAR(20) NOT NULL,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_court_media_court FOREIGN KEY (court_id) REFERENCES courts(id) ON DELETE CASCADE,
    INDEX idx_court_media_court_id (court_id)
);

CREATE TABLE IF NOT EXISTS time_slots (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    court_id BIGINT NOT NULL,
    slot_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'AVAILABLE',
    hold_expires_at DATETIME NULL,
    version INT NOT NULL DEFAULT 1,
    CONSTRAINT fk_time_slots_court FOREIGN KEY (court_id) REFERENCES courts(id) ON DELETE CASCADE,
    INDEX idx_time_slots_court_date (court_id, slot_date)
);

-- Additive HOLD-session tables. Existing time_slots rows remain unchanged;
-- active_slot_id provides a MySQL uniqueness fence for one live session per slot.
CREATE TABLE IF NOT EXISTS hold_sessions (
    id VARCHAR(36) NOT NULL PRIMARY KEY,
    customer_id BIGINT NOT NULL,
    court_id BIGINT NOT NULL,
    slot_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at DATETIME NOT NULL COMMENT 'UTC instant stored without timezone metadata',
    expires_at DATETIME NOT NULL COMMENT 'UTC instant stored without timezone metadata',
    version INT NOT NULL DEFAULT 1,
    INDEX idx_hold_sessions_customer (customer_id),
    INDEX idx_hold_sessions_expiry (status, expires_at)
);

CREATE TABLE IF NOT EXISTS hold_session_slots (
    session_id VARCHAR(36) NOT NULL,
    slot_id BIGINT NOT NULL,
    active_slot_id BIGINT NULL,
    state VARCHAR(20) NOT NULL,
    court_id BIGINT NOT NULL,
    venue_id BIGINT NOT NULL,
    slot_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    price_per_hour DECIMAL(12, 2) NOT NULL,
    total_amount DECIMAL(12, 2) NOT NULL,
    created_at DATETIME NOT NULL COMMENT 'UTC instant stored without timezone metadata',
    updated_at DATETIME NOT NULL COMMENT 'UTC instant stored without timezone metadata',
    PRIMARY KEY (session_id, slot_id),
    UNIQUE KEY uq_hold_session_active_slot (active_slot_id),
    INDEX idx_hold_session_slots_slot (slot_id),
    CONSTRAINT fk_hold_session_slots_session FOREIGN KEY (session_id) REFERENCES hold_sessions(id),
    CONSTRAINT fk_hold_session_slots_slot FOREIGN KEY (slot_id) REFERENCES time_slots(id)
);

CREATE TABLE IF NOT EXISTS hold_operations (
    idempotency_key VARCHAR(100) NOT NULL PRIMARY KEY,
    operation_type VARCHAR(30) NOT NULL,
    payload_hash CHAR(64) NOT NULL,
    session_id VARCHAR(36) NULL,
    response_payload JSON NOT NULL,
    created_at DATETIME NOT NULL COMMENT 'UTC instant stored without timezone metadata',
    INDEX idx_hold_operations_session (session_id),
    CONSTRAINT fk_hold_operations_session FOREIGN KEY (session_id) REFERENCES hold_sessions(id)
);

CREATE TABLE IF NOT EXISTS court_reviews (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    booking_id BIGINT NULL,
    court_id BIGINT NOT NULL,
    customer_id BIGINT NOT NULL,
    customer_name VARCHAR(100) NOT NULL,
    rating INT NOT NULL,
    comment VARCHAR(500) NOT NULL,
    owner_reply VARCHAR(500) NULL,
    replied_at DATETIME NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'VISIBLE',
    report_reason VARCHAR(255) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_court_reviews_court
        FOREIGN KEY (court_id) REFERENCES courts(id) ON DELETE CASCADE,

    UNIQUE KEY uq_court_reviews_booking (booking_id),
    INDEX idx_court_reviews_court_id (court_id),
    INDEX idx_court_reviews_customer_id (customer_id)
);

INSERT IGNORE INTO sports_categories (id, name, status) VALUES
(1, 'Badminton', 'ACTIVE'),
(2, 'Football', 'ACTIVE'),
(3, 'Tennis', 'ACTIVE'),
(4, 'Pickleball', 'ACTIVE'),
(5, 'Basketball', 'ACTIVE');

INSERT IGNORE INTO venues (id, owner_id, name, status, address) VALUES
(1, 3, 'Saigon Sports Arena', 'ACTIVE', '19 Nguyen Huu Tho, Tan Phong, District 7, Ho Chi Minh City'),
(2, 3, 'Greenfield Sports Complex', 'ACTIVE', '245 Vo Van Ngan, Thu Duc, Ho Chi Minh City');

-- Repair only the two known demo venues from the old seed mapping (Customer ID 2).
-- Do not change ownership for other venues or rows with different names.
UPDATE venues
SET owner_id = 3, updated_at = CURRENT_TIMESTAMP
WHERE (id = 1 AND name = 'Saigon Sports Arena' AND owner_id = 2)
   OR (id = 2 AND name = 'Greenfield Sports Complex' AND owner_id = 2);

INSERT IGNORE INTO courts (id, venue_id, sport_category_id, name, price_per_hour, status) VALUES
(1, 1, 1, 'Badminton Court 1', 120000.00, 'ACTIVE'),
(2, 1, 1, 'Badminton Court 2', 120000.00, 'ACTIVE'),
(3, 1, 4, 'Pickleball Court 1', 150000.00, 'ACTIVE'),
(4, 2, 2, 'Football Pitch 5v5', 300000.00, 'ACTIVE');

-- Seed tomorrow's local (Asia/Ho_Chi_Minh) slots for the four known demo courts.
-- The overlap checks preserve any existing user-created schedule and make reruns idempotent.
INSERT INTO time_slots (court_id, slot_date, start_time, end_time, status, version)
SELECT c.id,
       DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY),
       '09:00:00', '10:00:00', 'AVAILABLE', 1
FROM courts c
JOIN venues v ON v.id = c.venue_id
WHERE c.id BETWEEN 1 AND 4
  AND c.status = 'ACTIVE'
  AND v.status = 'ACTIVE'
  AND ((c.id = 1 AND c.name = 'Badminton Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 2 AND c.name = 'Badminton Court 2' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 3 AND c.name = 'Pickleball Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 4 AND c.name = 'Football Pitch 5v5' AND v.id = 2 AND v.name = 'Greenfield Sports Complex'))
  AND NOT EXISTS (
      SELECT 1 FROM time_slots existing
      WHERE existing.court_id = c.id
        AND existing.slot_date = DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY)
        AND existing.start_time < '10:00:00'
        AND existing.end_time > '09:00:00'
  );

INSERT INTO time_slots (court_id, slot_date, start_time, end_time, status, version)
SELECT c.id,
       DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY),
       '10:00:00', '11:00:00', 'AVAILABLE', 1
FROM courts c
JOIN venues v ON v.id = c.venue_id
WHERE c.id BETWEEN 1 AND 4
  AND c.status = 'ACTIVE'
  AND v.status = 'ACTIVE'
  AND ((c.id = 1 AND c.name = 'Badminton Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 2 AND c.name = 'Badminton Court 2' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 3 AND c.name = 'Pickleball Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 4 AND c.name = 'Football Pitch 5v5' AND v.id = 2 AND v.name = 'Greenfield Sports Complex'))
  AND NOT EXISTS (
      SELECT 1 FROM time_slots existing
      WHERE existing.court_id = c.id
        AND existing.slot_date = DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY)
        AND existing.start_time < '11:00:00'
        AND existing.end_time > '10:00:00'
  );

INSERT INTO time_slots (court_id, slot_date, start_time, end_time, status, version)
SELECT c.id,
       DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY),
       '11:00:00', '12:00:00', 'AVAILABLE', 1
FROM courts c
JOIN venues v ON v.id = c.venue_id
WHERE c.id BETWEEN 1 AND 4
  AND c.status = 'ACTIVE'
  AND v.status = 'ACTIVE'
  AND ((c.id = 1 AND c.name = 'Badminton Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 2 AND c.name = 'Badminton Court 2' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 3 AND c.name = 'Pickleball Court 1' AND v.id = 1 AND v.name = 'Saigon Sports Arena')
    OR (c.id = 4 AND c.name = 'Football Pitch 5v5' AND v.id = 2 AND v.name = 'Greenfield Sports Complex'))
  AND NOT EXISTS (
      SELECT 1 FROM time_slots existing
      WHERE existing.court_id = c.id
        AND existing.slot_date = DATE_ADD(DATE(DATE_ADD(UTC_TIMESTAMP(), INTERVAL 7 HOUR)), INTERVAL 1 DAY)
        AND existing.start_time < '12:00:00'
        AND existing.end_time > '11:00:00'
  );
