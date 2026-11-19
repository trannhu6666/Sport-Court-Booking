CREATE DATABASE IF NOT EXISTS soa_court_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE soa_court_db;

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

CREATE TABLE IF NOT EXISTS court_reviews (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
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
    CONSTRAINT fk_court_reviews_court FOREIGN KEY (court_id) REFERENCES courts(id) ON DELETE CASCADE,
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
(1, 2, 'Saigon Sports Arena', 'ACTIVE', '19 Nguyen Huu Tho, Tan Phong, District 7, Ho Chi Minh City'),
(2, 2, 'Greenfield Sports Complex', 'ACTIVE', '245 Vo Van Ngan, Thu Duc, Ho Chi Minh City');

INSERT IGNORE INTO courts (id, venue_id, sport_category_id, name, price_per_hour, status) VALUES
(1, 1, 1, 'Badminton Court 1', 120000.00, 'ACTIVE'),
(2, 1, 1, 'Badminton Court 2', 120000.00, 'ACTIVE'),
(3, 1, 4, 'Pickleball Court 1', 150000.00, 'ACTIVE'),
(4, 2, 2, 'Football Pitch 5v5', 300000.00, 'ACTIVE');