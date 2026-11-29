USE soa_court_payment_db;

ALTER TABLE payments
    MODIFY COLUMN customer_id BIGINT NULL,
    ADD COLUMN owner_id BIGINT NULL AFTER customer_id;
