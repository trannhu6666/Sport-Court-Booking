USE auth_db;

INSERT INTO users (
    `full_name`,
    `email`,
    `phone`,
    `password_salt`,
    `password_hash`,
    `role`,
    `is_active`,
    `email_verified`,
    `created_at`
) VALUES
    (
        'CourtBook Admin',
        'admin@courtbook.com',
        NULL,
        'a1000000000000000000000000000001',
        '7ae52c6b25063e9714ad2efb8463d4a7fde44c8fc4cc414638c284af5a6ce24a',
        'ADMIN',
        1,
        1,
        '2026-11-29 00:00:00'
    ),
    (
        'CourtBook Customer',
        'customer@courtbook.com',
        NULL,
        'c2000000000000000000000000000002',
        '80d6624e8169de3e060534a2e87129705191eb2be6377ee36ea874bb7af73d3b',
        'CUSTOMER',
        1,
        1,
        '2026-11-29 00:00:00'
    ),
    (
        'CourtBook Owner',
        'owner@courtbook.com',
        NULL,
        '0b000000000000000000000000000003',
        '32aacd03b15752b4366040a9d04eea998d7d0f3af11cc5e47533016e17274531',
        'OWNER',
        1,
        1,
        '2026-11-29 00:00:00'
    )
ON DUPLICATE KEY UPDATE
    `full_name` = VALUES(`full_name`),
    `phone` = VALUES(`phone`),
    `password_salt` = VALUES(`password_salt`),
    `password_hash` = VALUES(`password_hash`),
    `role` = VALUES(`role`),
    `is_active` = VALUES(`is_active`),
    `email_verified` = VALUES(`email_verified`),
    `created_at` = VALUES(`created_at`);
