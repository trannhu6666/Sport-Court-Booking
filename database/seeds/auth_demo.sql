-- Development-only demo identities. Password hashes use Auth's PBKDF2-SHA256
-- implementation (310,000 iterations); plaintext credentials are documented separately.
INSERT INTO users (
    full_name, email, phone, password_salt, password_hash, `role`,
    is_active, email_verified
) VALUES
    ('CourtBook Admin', 'admin@courtbook.com', NULL,
     '8277feabc0032411bc23d044d5d3e670', 'c9937a7b37c566cba00c84dd5f20f07071ddb4de33505d0cb0a7dd5a5c67d7f8', 'ADMIN', 1, 1),
    ('Nguyễn Minh Anh', 'customer@courtbook.com', '0900000002',
     '3e1c120df858b4117a78abd77edece42', 'bc9910c92c7a6fc57eb5b0a1c46c4d1441ca2a47a17645d98b1cc93721bae6ba', 'CUSTOMER', 1, 1),
    ('CourtBook Owner', 'owner@courtbook.com', NULL,
     '89a61969df54930cd5bdd80a7880b7ed', '211183b9ddaa3d527e1f2aadc425b28e92c8855f3f2cbc37f7d04f14f359e0c8', 'OWNER', 1, 1),
    ('CourtBook Owner Two', 'owner2@courtbook.com', NULL,
     '0d34712c012196c4082eeaab15aa2203', 'e818bb189ba286fd8c6272e1cd78bc4ec43dad597a68e3c56ac4d8e27056bd2a', 'OWNER', 1, 1),
    ('Trần Quốc Bảo', 'customer2@courtbook.com', '0900000003',
     '353602c92a8436e66f55ffa2a950df7d', 'f88e08bccbd1b0e486b62b7b690ac6a286cef17ea8b90e90ec92d7758b29591a', 'CUSTOMER', 1, 1),
    ('Lê Thu Hà', 'customer3@courtbook.com', '0900000004',
     'ee9a5c2ecde50a45ce9fa50c4a489c2f', '97a4a8d2682e353ac8f9721e543c3684c5d4c87cc9e0c3e1613899dd177445ea', 'CUSTOMER', 1, 1)
ON DUPLICATE KEY UPDATE
    full_name = VALUES(full_name),
    phone = VALUES(phone),
    password_salt = VALUES(password_salt),
    password_hash = VALUES(password_hash),
    `role` = VALUES(`role`),
    is_active = VALUES(is_active),
    email_verified = VALUES(email_verified);
