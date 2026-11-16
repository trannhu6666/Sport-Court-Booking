CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL CHECK(length(full_name) BETWEEN 1 AND 120),
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT,
    password_salt TEXT,
    password_hash TEXT,
    google_subject TEXT UNIQUE,
    role TEXT NOT NULL CHECK(role IN ('CUSTOMER', 'OWNER', 'ADMIN')) DEFAULT 'CUSTOMER',
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    email_verified INTEGER NOT NULL DEFAULT 0 CHECK(email_verified IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(password_hash IS NOT NULL OR google_subject IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_auth_users_role_status ON users(role, is_active);
CREATE INDEX IF NOT EXISTS idx_auth_users_created ON users(created_at);

CREATE TRIGGER IF NOT EXISTS trg_auth_users_updated_at
AFTER UPDATE OF full_name, phone, password_salt, password_hash, google_subject, role, is_active, email_verified ON users
FOR EACH ROW BEGIN
    UPDATE users SET updated_at=CURRENT_TIMESTAMP WHERE id=OLD.id;
END;
