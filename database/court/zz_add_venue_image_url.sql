-- Additive Venue image URL storage; the NULL default preserves existing Venues.
ALTER TABLE venues
    ADD COLUMN image_url VARCHAR(500) NULL AFTER address;
