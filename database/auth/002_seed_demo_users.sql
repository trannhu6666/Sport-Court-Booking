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
        'c7cf88b995215a6226fb7e2fc71154e8',
        '034a15d481e843cb78b50f9c18edac6c0075d2873df000f93e16da58db662710',
        'ADMIN',
        1,
        1,
        '2026-11-16 14:53:20'
    ), 
    (
        'CourtBook Customer',
        'customer@courtbook.com',
        NULL,
        'c4623fe2fbf1b35afa581bbe4bec124d',
        'd39e10093c15fbe149fc8df46c80c218c7f2a41862e0b4906d7bc5631273b6a6',
        'CUSTOMER',
        1,
        1,
        '2026-11-16 14:53:20'
    ), 
    (
        'CourtBook Owner',
        'owner@courtbook.com',
        NULL,
        '2ba90b102efb345fe922ef4dbe12c429',
        '54672d5e8fa716c6aeb84ce7920ab2debceb62eaf14f1d18fb420325dcae5bf8',
        'OWNER',
        1,
        1,
        '2026-11-16 14:53:20'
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
