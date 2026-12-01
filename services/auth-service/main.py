"""TV1 Auth/User service backed by its own MySQL database."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

import jwt
import pymysql
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, field_validator
from metrics import setup_metrics


load_dotenv(Path(__file__).resolve().with_name(".env"))
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv(
    "AUTH_DATABASE_URL", "mysql+pymysql://root:rootpassword@127.0.0.1:3307/auth_db"
)
IS_SQLITE = DATABASE_URL.startswith("sqlite:///")
DB_PATH = Path(DATABASE_URL.removeprefix("sqlite:///")) if IS_SQLITE else None
JWT_SECRET = os.getenv("JWT_SECRET_KEY") or os.getenv("AUTH_JWT_SECRET", "")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_ISSUER = os.getenv("AUTH_JWT_ISSUER", "sport-court-auth")
JWT_TTL_SECONDS = int(os.getenv("AUTH_JWT_TTL_SECONDS", "3600"))
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")

SQLITE_SCHEMA = """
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
"""


class DatabaseConnection:
    """DB-API adapter keeps SQLite available for isolated local development."""

    def __init__(self):
        if IS_SQLITE:
            assert DB_PATH is not None
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            self.raw = sqlite3.connect(DB_PATH, timeout=10)
            self.raw.row_factory = sqlite3.Row
            self.raw.execute("PRAGMA foreign_keys = ON")
            self.is_sqlite = True
            return

        url = DATABASE_URL.replace("mysql+pymysql://", "mysql://", 1)
        parsed = urlsplit(url)
        if parsed.scheme != "mysql" or not parsed.hostname or not parsed.path.strip("/"):
            raise RuntimeError("DATABASE_URL must be MySQL or a SQLite URL for local development")
        self.raw = pymysql.connect(
            host=parsed.hostname,
            port=parsed.port or 3306,
            user=unquote(parsed.username or "root"),
            password=unquote(parsed.password or ""),
            database=unquote(parsed.path.strip("/")),
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
        self.is_sqlite = False

    def execute(self, statement: str, params=()):
        if self.is_sqlite:
            return self.raw.execute(statement, params)
        cursor = self.raw.cursor()
        cursor.execute(statement.replace("?", "%s"), params)
        return cursor

    def executescript(self, script: str) -> None:
        if not self.is_sqlite:
            raise RuntimeError("MySQL schema is installed from database/auth/*.sql")
        self.raw.executescript(script)

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()

app = FastAPI(title="Sport Court Booking Auth Service", version="1.0.0", description="TV1-owned users, authentication, profiles and RBAC")
setup_metrics(app)
origins = [item.strip() for item in os.getenv("AUTH_CORS_ORIGINS", "*").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name cannot be blank.")
        return cleaned


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name cannot be blank.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = re.sub(r"[\s-]", "", value)
        if normalized.startswith("+84"):
            normalized = "0" + normalized[3:]
        if not re.fullmatch(r"0(?:3[2-9]|5[25689]|70|75|7[6-9]|8[1-9]|9[0-9])\d{7}", normalized):
            raise ValueError("Enter a valid Vietnamese mobile number with an assigned mobile prefix.")
        return normalized


class GoogleCredential(BaseModel):
    credential: str = Field(min_length=20)


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserRoleUpdate(BaseModel):
    role: Literal["CUSTOMER", "OWNER", "ADMIN"]


def db():
    return DatabaseConnection()


@contextmanager
def connection():
    conn = db()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction():
    conn = db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize():
    with transaction() as conn:
        if IS_SQLITE:
            conn.executescript(SQLITE_SCHEMA)
        else:
            # MySQL imports database/auth/*.sql when the auth database volume is first created.
            conn.execute("SELECT 1")
        # Optional first-run admin bootstrap. Never ship or silently create a default credential.
        email, password = os.getenv("AUTH_SEED_ADMIN_EMAIL", "").strip().lower(), os.getenv("AUTH_SEED_ADMIN_PASSWORD", "")
        if email and password and not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            salt, digest = hash_password(password)
            conn.execute("INSERT INTO users(full_name,email,password_salt,password_hash,`role`,is_active,email_verified) VALUES(?,?,?,?, 'ADMIN',1,1)", (os.getenv("AUTH_SEED_ADMIN_NAME", "System Administrator"), email, salt, digest))


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt: str, expected: str) -> bool:
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 310_000).hex()
    return hmac.compare_digest(actual, expected)


def public_user(row) -> dict:
    return {"id": row["id"], "full_name": row["full_name"], "email": row["email"], "phone": row["phone"], "role": row["role"], "is_active": bool(row["is_active"]), "email_verified": bool(row["email_verified"]), "created_at": row["created_at"]}


def issue_token(user: dict) -> str:
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token signing is not configured")
    if JWT_ALGORITHM != "HS256":
        raise HTTPException(503, "Auth token algorithm must be HS256")
    now = int(time.time())
    return jwt.encode({"sub": str(user["id"]), "role": user["role"], "full_name": user["full_name"], "email": user["email"], "iat": now, "exp": now + JWT_TTL_SECONDS, "iss": JWT_ISSUER}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def token_response(row) -> dict:
    user = public_user(row)
    return {"access_token": issue_token(user), "token_type": "bearer", "expires_in": JWT_TTL_SECONDS, "user": user}


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token verification is not configured")
    if JWT_ALGORITHM != "HS256":
        raise HTTPException(503, "Auth token algorithm must be HS256")
    try:
        claims = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM], issuer=JWT_ISSUER, options={"require": ["sub", "role", "exp", "iss"]})
        user_id = int(claims["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid or expired bearer token", headers={"WWW-Authenticate": "Bearer"})
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not row or not row["is_active"] or row["role"] != claims["role"]:
        raise HTTPException(401, "Account is unavailable or token is revoked", headers={"WWW-Authenticate": "Bearer"})
    return public_user(row)


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "ADMIN":
        raise HTTPException(403, "Administrator role required")
    return user


@app.on_event("startup")
def startup():
    initialize()


@app.get("/health", tags=["health"])
def health():
    try:
        with connection() as conn:
            conn.execute("SELECT 1")
        return {"status": "ok", "service": "auth-service", "database": "ok"}
    except (sqlite3.Error, pymysql.MySQLError):
        raise HTTPException(503, "Auth database unavailable")


@app.post("/api/v1/auth/register", status_code=201, tags=["auth"])
def register(payload: Registration):
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token signing is not configured")
    email = str(payload.email).strip().lower()
    salt, digest = hash_password(payload.password)
    try:
        with transaction() as conn:
            cursor = conn.execute("INSERT INTO users(full_name,email,password_salt,password_hash,`role`,is_active,email_verified) VALUES(?,?,?,?, 'CUSTOMER',1,0)", (payload.full_name.strip(), email, salt, digest))
            row = conn.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,)).fetchone()
        return token_response(row)
    except (sqlite3.IntegrityError, pymysql.err.IntegrityError):
        raise HTTPException(409, "An account with this email already exists")


@app.post("/api/v1/auth/login", tags=["auth"])
def login(payload: Credentials):
    email = str(payload.email).strip().lower()
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    # Deliberately return the same error for unknown, inactive and wrong-password accounts.
    if (
        not row
        or not row["is_active"]
        or not row["password_salt"]
        or not row["password_hash"]
        or not verify_password(payload.password, row["password_salt"], row["password_hash"])
    ):
        raise HTTPException(401, "Email or password is incorrect, or the account is inactive")
    return token_response(row)


@app.post("/api/v1/auth/google", tags=["auth"])
def google_login(payload: GoogleCredential):
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token signing is not configured")
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google OAuth is not configured")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
    except ImportError:
        raise HTTPException(503, "Google sign-in dependencies are not installed")
    try:
        claims = id_token.verify_oauth2_token(payload.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except Exception:
        raise HTTPException(401, "Google credential is invalid or expired")
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com") or not claims.get("email_verified"):
        raise HTTPException(401, "Google account email is not verified")
    email = str(claims.get("email", "")).strip().lower()
    if not email:
        raise HTTPException(401, "Google credential does not contain an email")
    google_subject = str(claims.get("sub", "")).strip()
    if not google_subject:
        raise HTTPException(401, "Google credential does not contain an account identifier")
    with transaction() as conn:
        # Google `sub` is the stable identity. Resolve it before email so an
        # email change cannot create a second account or sign into another one.
        row = conn.execute("SELECT * FROM users WHERE google_subject=?", (google_subject,)).fetchone()
        if row:
            if not row["is_active"]:
                raise HTTPException(403, "Account is inactive")
            email_owner = conn.execute("SELECT id FROM users WHERE email=? AND id<>?", (email, row["id"])).fetchone()
            if email_owner:
                raise HTTPException(409, "Google email is already associated with another account")
            if row["email"].lower() != email:
                conn.execute("UPDATE users SET email=?,email_verified=1 WHERE id=?", (email, row["id"]))
                row = conn.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
        else:
            row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if row and not row["is_active"]:
                raise HTTPException(403, "Account is inactive")
            if row and row["google_subject"]:
                raise HTTPException(401, "Google identity does not match this account")
            if not row:
                conn.execute("INSERT INTO users(full_name,email,`role`,is_active,email_verified,google_subject) VALUES(?,?,'CUSTOMER',1,1,?)", (str(claims.get("name") or email[:120])[:120], email, google_subject))
                row = conn.execute("SELECT * FROM users WHERE google_subject=?", (google_subject,)).fetchone()
            else:
                conn.execute("UPDATE users SET google_subject=?,email_verified=1 WHERE id=?", (google_subject, row["id"]))
                row = conn.execute("SELECT * FROM users WHERE id=?", (row["id"],)).fetchone()
    return token_response(row)


@app.get("/api/v1/auth/config", tags=["auth"])
def auth_config():
    # Google OAuth client IDs are public browser identifiers, never client secrets.
    return {"google_enabled": bool(GOOGLE_CLIENT_ID), "google_client_id": GOOGLE_CLIENT_ID or None}


@app.get("/api/v1/users/me", tags=["users"])
def get_me(user: dict = Depends(current_user)):
    return user


@app.patch("/api/v1/users/me", tags=["users"])
def update_me(payload: ProfileUpdate, user: dict = Depends(current_user)):
    with transaction() as conn:
        conn.execute("UPDATE users SET full_name=?,phone=? WHERE id=?", (payload.full_name.strip(), payload.phone.strip() if payload.phone else None, user["id"]))
        row = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    return public_user(row)


@app.get("/api/v1/admin/users", tags=["admin"], dependencies=[Depends(require_admin)])
def list_users(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), role: Literal["CUSTOMER", "OWNER", "ADMIN"] | None = None, is_active: bool | None = None, q: str | None = Query(None, max_length=120)):
    sql, params = "SELECT * FROM users WHERE 1=1", []
    if role:
        sql += " AND `role`=?"; params.append(role)
    if is_active is not None:
        sql += " AND is_active=?"; params.append(int(is_active))
    if q:
        sql += " AND (email LIKE ? OR full_name LIKE ?)"; params.extend([f"%{q}%", f"%{q}%"])
    with connection() as conn:
        rows = conn.execute(sql + " ORDER BY id DESC LIMIT ? OFFSET ?", (*params, limit, offset)).fetchall()
    return [public_user(row) for row in rows]


@app.get("/api/v1/admin/owners", tags=["admin"], dependencies=[Depends(require_admin)])
def list_owners(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100), is_active: bool | None = None, q: str | None = Query(None, max_length=120)):
    sql, params = "SELECT * FROM users WHERE `role`='OWNER'", []
    if is_active is not None:
        sql += " AND is_active=?"; params.append(int(is_active))
    if q:
        sql += " AND (email LIKE ? OR full_name LIKE ?)"; params.extend([f"%{q}%", f"%{q}%"])
    with connection() as conn:
        rows = conn.execute(sql + " ORDER BY id DESC LIMIT ? OFFSET ?", (*params, limit, offset)).fetchall()
    return [public_user(row) for row in rows]


@app.get("/api/v1/admin/users/{user_id}", tags=["admin"], dependencies=[Depends(require_admin)])
def get_user(user_id: int):
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "User not found")
    return public_user(row)


@app.get("/internal/users/summaries", tags=["internal"])
def internal_user_summaries(
    user_ids: list[int] = Query(min_length=1, max_length=100),
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
):
    configured = os.getenv("INTERNAL_TOKEN", "")
    if not configured:
        raise HTTPException(503, "Internal service authentication is not configured")
    if not x_internal_token or not hmac.compare_digest(x_internal_token, configured):
        raise HTTPException(401, "Invalid internal service credential")
    ids = sorted(set(user_ids))
    if any(user_id <= 0 for user_id in ids):
        raise HTTPException(422, "User IDs must be positive")
    placeholders = ",".join("?" for _ in ids)
    with connection() as conn:
        rows = conn.execute(
            f"SELECT id,full_name,phone FROM users WHERE id IN ({placeholders})", tuple(ids)
        ).fetchall()
    return [{"id": row["id"], "full_name": row["full_name"], "phone": row["phone"]} for row in rows]


@app.get("/internal/users/{user_id}/role", tags=["internal"])
def internal_user_role(
    user_id: int,
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
):
    configured = os.getenv("INTERNAL_TOKEN", "")
    if not configured:
        raise HTTPException(503, "Internal service authentication is not configured")
    if not x_internal_token or not hmac.compare_digest(x_internal_token, configured):
        raise HTTPException(401, "Invalid internal service credential")
    with connection() as conn:
        row = conn.execute("SELECT id, `role`, is_active FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "User not found")
    return {"user_id": row["id"], "role": row["role"], "is_active": bool(row["is_active"])}


@app.patch("/api/v1/admin/users/{user_id}/status", tags=["admin"])
def set_user_status(user_id: int, payload: UserStatusUpdate, actor: dict = Depends(require_admin)):
    if actor["id"] == user_id and not payload.is_active:
        raise HTTPException(409, "Administrators cannot deactivate their own account")
    with transaction() as conn:
        target = conn.execute("SELECT `role`,is_active FROM users WHERE id=?", (user_id,)).fetchone()
        if not target:
            raise HTTPException(404, "User not found")
        if not payload.is_active and target["role"] == "ADMIN" and target["is_active"]:
            active_admins = conn.execute("SELECT COUNT(*) AS total FROM users WHERE `role`='ADMIN' AND is_active=1").fetchone()["total"]
            if active_admins <= 1:
                raise HTTPException(409, "The last active administrator cannot be deactivated")
        conn.execute("UPDATE users SET is_active=? WHERE id=?", (int(payload.is_active), user_id))
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return public_user(row)


@app.patch("/api/v1/admin/users/{user_id}/role", tags=["admin"])
def set_user_role(user_id: int, payload: UserRoleUpdate, actor: dict = Depends(require_admin)):
    if actor["id"] == user_id and payload.role != "ADMIN":
        raise HTTPException(409, "Administrators cannot change their own role")
    with transaction() as conn:
        target = conn.execute("SELECT `role`,is_active FROM users WHERE id=?", (user_id,)).fetchone()
        if not target:
            raise HTTPException(404, "User not found")
        if payload.role != "ADMIN" and target["role"] == "ADMIN" and target["is_active"]:
            active_admins = conn.execute("SELECT COUNT(*) AS total FROM users WHERE `role`='ADMIN' AND is_active=1").fetchone()["total"]
            if active_admins <= 1:
                raise HTTPException(409, "The last active administrator cannot be demoted")
        conn.execute("UPDATE users SET `role`=? WHERE id=?", (payload.role, user_id))
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    return public_user(row)
