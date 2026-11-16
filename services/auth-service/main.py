"""TV1 Auth/User service. Owns the auth SQLite database and issues HS256 access tokens."""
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

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, field_validator


ROOT = Path(__file__).resolve().parents[2]
load_dotenv(Path(__file__).resolve().with_name(".env"))
DATABASE_URL = os.getenv("AUTH_DATABASE_URL", f"sqlite:///{ROOT / 'database/auth/auth.sqlite3'}")
if not DATABASE_URL.startswith("sqlite:///"):
    raise RuntimeError("AUTH_DATABASE_URL currently supports a dedicated SQLite database URL only")
DB_PATH = Path(DATABASE_URL.removeprefix("sqlite:///"))
JWT_SECRET = os.getenv("AUTH_JWT_SECRET", "")
JWT_ISSUER = os.getenv("AUTH_JWT_ISSUER", "sport-court-auth")
JWT_TTL_SECONDS = int(os.getenv("AUTH_JWT_TTL_SECONDS", "3600"))
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
SCHEMA = ROOT / "database/auth/001_create_auth_schema.sql"

app = FastAPI(title="Sport Court Booking Auth Service", version="1.0.0", description="TV1-owned users, authentication, profiles and RBAC")
origins = [item.strip() for item in os.getenv("AUTH_CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",") if item.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Registration(Credentials):
    full_name: str = Field(min_length=1, max_length=120)


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)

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
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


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
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        # Optional first-run admin bootstrap. Never ship or silently create a default credential.
        email, password = os.getenv("AUTH_SEED_ADMIN_EMAIL", "").strip().lower(), os.getenv("AUTH_SEED_ADMIN_PASSWORD", "")
        if email and password and not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            salt, digest = hash_password(password)
            conn.execute("INSERT INTO users(full_name,email,password_salt,password_hash,role,is_active,email_verified) VALUES(?,?,?,?, 'ADMIN',1,1)", (os.getenv("AUTH_SEED_ADMIN_NAME", "System Administrator"), email, salt, digest))


def hash_password(password: str) -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt: str, expected: str) -> bool:
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 310_000).hex()
    return hmac.compare_digest(actual, expected)


def public_user(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "full_name": row["full_name"], "email": row["email"], "phone": row["phone"], "role": row["role"], "is_active": bool(row["is_active"]), "email_verified": bool(row["email_verified"]), "created_at": row["created_at"]}


def issue_token(user: dict) -> str:
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token signing is not configured")
    now = int(time.time())
    return jwt.encode({"sub": str(user["id"]), "role": user["role"], "email": user["email"], "iat": now, "exp": now + JWT_TTL_SECONDS, "iss": JWT_ISSUER}, JWT_SECRET, algorithm="HS256")


def token_response(row: sqlite3.Row) -> dict:
    user = public_user(row)
    return {"access_token": issue_token(user), "token_type": "bearer", "expires_in": JWT_TTL_SECONDS, "user": user}


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token verification is not configured")
    try:
        claims = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"], issuer=JWT_ISSUER, options={"require": ["sub", "role", "exp", "iss"]})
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
    except sqlite3.Error:
        raise HTTPException(503, "Auth database unavailable")


@app.post("/api/v1/auth/register", status_code=201, tags=["auth"])
def register(payload: Registration):
    if not JWT_SECRET:
        raise HTTPException(503, "Auth token signing is not configured")
    email = str(payload.email).strip().lower()
    salt, digest = hash_password(payload.password)
    try:
        with transaction() as conn:
            cursor = conn.execute("INSERT INTO users(full_name,email,password_salt,password_hash,role,is_active,email_verified) VALUES(?,?,?,?, 'CUSTOMER',1,0)", (payload.full_name.strip(), email, salt, digest))
            row = conn.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,)).fetchone()
        return token_response(row)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account with this email already exists")


@app.post("/api/v1/auth/login", tags=["auth"])
def login(payload: Credentials):
    email = str(payload.email).strip().lower()
    with connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    # Deliberately return the same error for unknown, inactive and wrong-password accounts.
    if not row or not row["is_active"] or not verify_password(payload.password, row["password_salt"], row["password_hash"]):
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
    with transaction() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if row and not row["is_active"]:
            raise HTTPException(403, "Account is inactive")
        if not row:
            conn.execute("INSERT INTO users(full_name,email,role,is_active,email_verified,google_subject) VALUES(?,?,'CUSTOMER',1,1,?)", (str(claims.get("name") or email[:120])[:120], email, str(claims["sub"])))
            row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        elif not row["google_subject"]:
            conn.execute("UPDATE users SET google_subject=?,email_verified=1 WHERE id=?", (str(claims["sub"]), row["id"]))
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
        sql += " AND role=?"; params.append(role)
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


@app.patch("/api/v1/admin/users/{user_id}/status", tags=["admin"])
def set_user_status(user_id: int, payload: UserStatusUpdate, actor: dict = Depends(require_admin)):
    if actor["id"] == user_id and not payload.is_active:
        raise HTTPException(409, "Administrators cannot deactivate their own account")
    with transaction() as conn:
        result = conn.execute("UPDATE users SET is_active=? WHERE id=?", (int(payload.is_active), user_id))
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if result.rowcount == 0:
        raise HTTPException(404, "User not found")
    return public_user(row)


@app.patch("/api/v1/admin/users/{user_id}/role", tags=["admin"])
def set_user_role(user_id: int, payload: UserRoleUpdate, actor: dict = Depends(require_admin)):
    if actor["id"] == user_id and payload.role != "ADMIN":
        raise HTTPException(409, "Administrators cannot change their own role")
    with transaction() as conn:
        result = conn.execute("UPDATE users SET role=? WHERE id=?", (payload.role, user_id))
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if result.rowcount == 0:
        raise HTTPException(404, "User not found")
    return public_user(row)
