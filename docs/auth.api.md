# Auth/User API Contract (TV1)

**Status:** Implemented locally; shared JWT configuration and cross-service integration still need confirmation.

## Service

- Direct local base URL: `http://localhost:8000`
- Health: `GET /health`
- OpenAPI UI: `GET /docs`; schema: `GET /openapi.json`
- Database: Auth Service's own SQLite database; no cross-service foreign keys.
- All requests and responses use JSON unless noted.
- Protected endpoints use `Authorization: Bearer <access_token>`.

## Local test accounts

These accounts exist in the local Auth database. The shared development password is `Password123`.

| Role | Email | Password | Sign-in site |
|---|---|---|---|
| `CUSTOMER` | `customer@courtbook.com` | `Password123` | Customer Web |
| `OWNER` | `owner@courtbook.com` | `Password123` | Management Web |
| `ADMIN` | `admin@courtbook.com` | `Password123` | Management Web |

For local development only. Do not use these credentials in a deployed environment. Recreating `database/auth/auth.sqlite3` removes these accounts.

## Roles and JWT

Roles are `CUSTOMER`, `OWNER`, and `ADMIN`. Public registration and Google sign-in create `CUSTOMER` users only. Customer Web accepts `CUSTOMER`; Management Web accepts `OWNER` and `ADMIN`.

JWT uses `HS256`. Claims:

```json
{
  "sub": "42",
  "role": "CUSTOMER",
  "email": "customer@courtbook.com",
  "iat": 1730000000,
  "exp": 1730003600,
  "iss": "sport-court-auth"
}
```

`sub` is the user's numeric ID encoded as a string. `exp` is controlled by `AUTH_JWT_TTL_SECONDS` (default 3600 seconds). Booking and Payment must verify using the same secret and claim names. No secret value belongs in this file.

## Endpoints

### Health

`GET /health` — public.

**200**

```json
{"status":"ok","service":"auth-service","database":"ok"}
```

**503:** `{"detail":"Auth database unavailable"}`

### Register

`POST /api/v1/auth/register` — public; new accounts always receive `CUSTOMER` role.

**Request**

```json
{"full_name":"New CourtBook Customer","email":"newcustomer@example.com","password":"Password123"}
```

Use an email address that is not already registered when trying this Register request.

**201** — token response (also used by Login and Google Login):

```json
{
  "access_token":"<signed-jwt>",
  "token_type":"bearer",
  "expires_in":3600,
  "user":{
    "id":43,"full_name":"New CourtBook Customer","email":"newcustomer@example.com",
    "phone":null,"role":"CUSTOMER","is_active":true,
    "email_verified":false,"created_at":"2026-11-16 10:00:00"
  }
}
```

**Other statuses:** `409` email already exists; `422` invalid email, password, or name; `503` signing key is not configured.

### Login

`POST /api/v1/auth/login` — public.

**Request**

```json
{"email":"customer@courtbook.com","password":"Password123"}
```

**200:** token response shown above.

**Other statuses:** `401` for wrong password, unknown email, or inactive account; `422` invalid request; `503` signing key is not configured.

### Google Login

`POST /api/v1/auth/google` — public. `credential` is the Google Identity Services ID token, not an access token.

**Request**

```json
{"credential":"<google-id-token>"}
```

**200:** token response shown above. A newly created Google user has `CUSTOMER` role and `email_verified: true`.

**Other statuses:** `401` invalid/expired token or unverified Google email; `403` inactive account; `422` invalid request; `503` Google client or dependencies not configured.

### Auth Configuration

`GET /api/v1/auth/config` — public.

**200**

```json
{"google_enabled":true,"google_client_id":"<public-client-id>"}
```

When Google is not configured, `google_enabled` is `false` and `google_client_id` is `null`. This endpoint never returns a client secret.

### Get Current User

`GET /api/v1/users/me` — any signed-in user; requires Bearer token.

**200:** public user object as in the token response's `user` field. **401:** missing, invalid, expired, or revoked token.

### Update Current User

`PATCH /api/v1/users/me` — any signed-in user; requires Bearer token.

**Request**

```json
{"full_name":"Updated Name","phone":"0912345678"}
```

`phone` is optional or `null`. If present, it must match an accepted Vietnamese mobile number format; `+84` values are stored in `0` form.

**200:** updated public user object. **401:** invalid token. **422:** invalid name or phone.

### Admin: List Users

`GET /api/v1/admin/users?offset=0&limit=50&role=CUSTOMER&is_active=true&q=customer` — `ADMIN` only; requires Bearer token. All query parameters are optional.

**200:** array of public user objects. **401:** invalid token. **403:** caller is not `ADMIN`. **422:** invalid query parameters; `limit` range is 1–100.

### Admin: Get User

`GET /api/v1/admin/users/{user_id}` — `ADMIN` only; requires Bearer token.

**200:** public user object. **401/403:** invalid token or role. **404:** user not found.

### Admin: Update User Status

`PATCH /api/v1/admin/users/{user_id}/status` — `ADMIN` only; requires Bearer token.

**Request**

```json
{"is_active":false}
```

**200:** updated public user object. **401/403:** invalid token or role. **404:** user not found. **409:** administrator cannot deactivate their own account. **422:** invalid body.

### Admin: Update User Role

`PATCH /api/v1/admin/users/{user_id}/role` — `ADMIN` only; requires Bearer token.

**Request**

```json
{"role":"OWNER"}
```

Allowed roles: `CUSTOMER`, `OWNER`, `ADMIN`.

**200:** updated public user object. **401/403:** invalid token or role. **404:** user not found. **409:** administrator cannot demote their own account. **422:** invalid body or role.

## Error response examples

Application error:

```json
{"detail":"Administrator role required"}
```

Input validation error (FastAPI):

```json
{"detail":[{"loc":["body","email"],"msg":"value is not a valid email address","type":"value_error"}]}
```

Common status meanings: `401` unauthenticated/invalid credentials; `403` role not allowed; `404` resource not found; `409` conflict; `422` invalid input; `503` service configuration/dependency unavailable.

## Environment variables

Defined in `services/auth-service/.env.example`:

| Variable | Purpose |
|---|---|
| `AUTH_JWT_SECRET` | Random signing key (at least 32 bytes); configure the same value securely for token consumers. Never commit the value. |
| `AUTH_JWT_ISSUER` | JWT issuer; default `sport-court-auth`. |
| `AUTH_JWT_TTL_SECONDS` | JWT lifetime in seconds; default `3600`. |
| `AUTH_DATABASE_URL` | Auth database location; defaults to the dedicated SQLite DB. |
| `AUTH_CORS_ORIGINS` | Comma-separated allowed browser origins. |
| `GOOGLE_CLIENT_ID` | Optional public Google OAuth client ID; requires authorized web origin. |
| `AUTH_SEED_ADMIN_EMAIL`, `AUTH_SEED_ADMIN_PASSWORD`, `AUTH_SEED_ADMIN_NAME` | Optional first-run Admin bootstrap; no default credentials. |

## Integration items to confirm

- **TV3:** use the shared `AUTH_JWT_SECRET`; confirm `sub` is read as a numeric user ID, role claim is `role`, and email claim is `email`. Their current env names are `BOOKING_JWT_SECRET`, `BOOKING_JWT_ROLE_CLAIM`, `BOOKING_JWT_EMAIL_CLAIM`, `PAYMENT_JWT_SECRET`, and `PAYMENT_JWT_ROLE_CLAIM`.
- **TV2:** confirm Owner-to-Venue ownership contract. Auth stores the `OWNER` role but does not own venue associations.
- **TV2 / integration lead:** confirm gateway route and production CORS origins. Local direct Auth port is `8000`.
- **Google setup:** provide/configure a valid `GOOGLE_CLIENT_ID` and authorized origin, then run a real Google login test.
- **TV1:** execute the Auth test plan and record real Pass/Fail evidence; the plan itself is not test evidence.
