-- Remove multi-tab checkout presence tracking.
-- Keep payment_handoff_active and payment_failed_at for VNPay lifecycle handling.
USE soa_court_booking_db;

DROP TABLE IF EXISTS checkout_tab_presence;
