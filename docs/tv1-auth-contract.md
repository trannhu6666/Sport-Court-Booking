# TV1 Auth/User Service Contract

Status: implemented locally by services/auth-service; deployment and shared-secret configuration are not verified. The service owns database/auth and has no foreign keys to Court, Booking, or Payment databases.

For request/response JSON examples, status codes, claims, and integration settings, see [`auth.api.md`](auth.api.md).

## Ownership and data model

Auth Service owns user identity, credentials, profile, role, active status, and verified email state. users.id is the numeric ID referenced by other services. Roles are CUSTOMER, OWNER, and ADMIN. Public registration and Google sign-in can only create CUSTOMER. Owner provisioning and role changes need coordination with Court venue ownership.

    USERS
    id (PK), full_name, email (unique), phone
    password_salt, password_hash, google_subject (unique)
    role, is_active, email_verified, created_at, updated_at

Passwords use PBKDF2-HMAC-SHA256 with per-user random salt. Only hashes and salts are stored. Google sign-in verifies ID token signature, audience, issuer, expiry and verified email. It is disabled until GOOGLE_CLIENT_ID is configured.

## HTTP conventions

- Base URL: http://localhost:8000; OpenAPI UI: /docs; OpenAPI JSON: /openapi.json.
- Protected routes use Authorization: Bearer <access_token>.
- JWT: HS256; sub is decimal user ID; role is the role name; email is included; exp, iat, and iss are present. Configure the same AUTH_JWT_SECRET in Booking's BOOKING_JWT_SECRET and Payment's PAYMENT_JWT_SECRET; their role claim defaults to role. Booking's email claim defaults to email.
- 401 means missing/invalid/expired token or invalid login; 403 means insufficient role/inactive Google account; 409 means duplicate email or conflicting operation; 422 means invalid input; 503 means signing or Google configuration unavailable.
- FastAPI validation errors use {"detail":[...]}; application errors use {"detail":"..."}.

## Endpoints

| Method and path | Access | Request | Success |
|---|---|---|---|
| GET /health | Public | — | 200 service and database health |
| POST /api/v1/auth/register | Public | full_name, email, password | 201 token response; active, unverified CUSTOMER |
| POST /api/v1/auth/login | Public | email, password | 200 token response; unknown, inactive and wrong password share 401 |
| POST /api/v1/auth/google | Public | credential: Google GIS ID token | 200 token response; disabled configuration returns 503 |
| GET /api/v1/auth/config | Public | — | 200 google_enabled and public google_client_id; contains no secret |
| GET /api/v1/users/me | Signed-in user | — | 200 public profile |
| PATCH /api/v1/users/me | Signed-in user | full_name, optional phone | 200 updated profile |
| GET /api/v1/admin/users?offset=0&limit=50&role=CUSTOMER&is_active=true&q=an | Admin | — | 200 user array; limit max 100 |
| GET /api/v1/admin/users/{user_id} | Admin | — | 200 user; 404 if missing |
| PATCH /api/v1/admin/users/{user_id}/status | Admin | is_active boolean | 200 updated user; self-deactivation returns 409 |
| PATCH /api/v1/admin/users/{user_id}/role | Admin | role: CUSTOMER, OWNER, or ADMIN | 200 updated user; self-demotion returns 409 |

Token response fields: access_token, token_type=bearer, expires_in, and user. Public user fields: id, full_name, email, phone, role, is_active, email_verified, created_at. Password hashes, salts and Google subject are never returned.

Admin endpoints list, deactivate and change account roles. Promoting a user to OWNER only grants the Auth role; creating or verifying that user's Venue ownership association remains a Court-service responsibility. Password reset and email verification workflows are not implemented.

## Browser adapter and settings

frontend/assets/js/tv1-auth.js publishes window.TV1_AUTH.getAccessToken() for protected requests. It stores the token in tab-scoped sessionStorage and applies a 30-minute client session limit. The server JWT lifetime is configured separately by AUTH_JWT_TTL_SECONDS (default 3600 seconds). Sign-in/Register is at customer/sign-in.html; the separate profile page is customer/account.html. Customer Web accepts CUSTOMER only; OWNER and ADMIN use Management Web.

The account page reads the API base URL from window.TV1_CONFIG.apiBaseUrl (default http://localhost:8000). It fetches the public Google client ID from /api/v1/auth/config, so setting GOOGLE_CLIENT_ID in the Auth Service .env enables the official Google button without duplicating that value in frontend code. Other service settings are AUTH_DATABASE_URL, AUTH_JWT_SECRET, AUTH_JWT_ISSUER, AUTH_JWT_TTL_SECONDS, and AUTH_CORS_ORIGINS. Optional admin bootstrap requires both AUTH_SEED_ADMIN_EMAIL and AUTH_SEED_ADMIN_PASSWORD; there is no default admin credential.

## TV1 welcome and Auth pages

TV1 owns frontend/customer/welcome.html, frontend/customer/sign-in.html, and frontend/customer/account.html. frontend/index.html opens the TV1 welcome landing page by default. Guest navigation links to Sign in and Register; after the Auth API validates an existing session, the welcome page shows authenticated links. The existing customer.html and shared customer navigation are owned by other members and remain unchanged. Register is customer/sign-in.html?mode=register. After CUSTOMER password or Google sign-in, TV1 redirects to a validated customer return path or customer.html. OWNER and ADMIN accounts are rejected on Customer Web and must sign in through Management Web.

## Independent run

From repository root:

    python -m venv .venv
    . .venv/bin/activate
    pip install -r services/auth-service/requirements.txt
    export AUTH_JWT_SECRET="replace-with-a-random-secret-of-at-least-32-bytes"
    cd services/auth-service
    ./.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000

If dependencies were installed before updating requirements, run pip install -r requirements.txt again from the Auth Service directory so the Google OAuth requests transport is installed too.

Schema applies at startup. For container use, mount persistent storage at /data; the Dockerfile stores SQLite at /data/auth.sqlite3.

## Pending cross-service confirmation

- TV3 must use the same signing secret and confirm role/email claim settings; no secret is committed.
- TV2/TV3 must confirm allowed browser origins and gateway routing. Local development reaches Auth directly on port 8000.
- Google OAuth requires a registered client ID and authorized browser origin; it is not considered verified until tested with project credentials.
- Email verification and password recovery need an agreed mail owner and flow; this service sends no email.
