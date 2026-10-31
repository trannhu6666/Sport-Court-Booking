-- Additive VNPay metadata for existing Payment attempts. Do not drop/reset data.
USE soa_court_payment_db;

ALTER TABLE payment_attempts
    ADD COLUMN gateway_txn_ref VARCHAR(100) NULL,
    ADD COLUMN gateway_transaction_no VARCHAR(100) NULL,
    ADD COLUMN gateway_response_code VARCHAR(10) NULL,
    ADD COLUMN gateway_transaction_status VARCHAR(10) NULL,
    ADD COLUMN gateway_paid_at DATETIME NULL,
    ADD UNIQUE KEY uq_payment_attempt_gateway_txn_ref (gateway_txn_ref);
