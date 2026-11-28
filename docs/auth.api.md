# Auth/User API Contract (TV1)

**Status:** Implemented locally; shared JWT configuration and cross-service integration still need confirmation.

## Service

- Direct local base URL: `http://localhost:8001`
- Health: `GET /health`
- OpenAPI UI: `GET /docs`; schema: `GET /openapi.json`
- Database: Auth Service's own MySQL 8.0 database, `auth_db`; no cross-service foreign keys.
- All requests and responses use JSON unless noted.
- Protected endpoints use `Authorization: Bearer <access_token>`.

Public registration creates `CUSTOMER` accounts; an Admin can promote an account to `OWNER`. This repository includes three **local/demo-only** MySQL accounts seeded by `database/auth/002_seed_demo_users.sql`. Do not apply these shared test credentials in production.

| Role | Email | Password |
|---|---|---|
| ADMIN | `admin@courtbook.com` | `Password123` |
| CUSTOMER (user) | `customer@courtbook.com` | `Password123` |
| OWNER | `owner@courtbook.com` | `Password123` |

The SQL preserves the users' SQLite PBKDF2 salts and hashes. A fresh MySQL data volume runs it automatically after `001_create_auth_schema.sql`. For an existing local Compose database, apply it from the repository root with:

```sh
docker compose exec -T auth-db sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' < database/auth/002_seed_demo_users.sql
```

The seed is idempotent for these three emails and resets their demo profile, password, role, and active state. It does not alter other users. Never use this seed in production.

## Run the Admin role smoke test

Start only the services needed for Auth and the shared web UI:

```sh
docker compose up -d --build auth-db auth-service nginx-gateway
```

Open `http://localhost:8080/admin.html` and sign in with the Admin account. To verify server-side RBAC directly, first obtain tokens:

```sh
ADMIN_TOKEN="$(curl -fsS http://localhost:8080/api/v1/auth/login -H 'Content-Type: application/json' -d '{"email":"admin@courtbook.com","password":"Password123"}' | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
OWNER_TOKEN="$(curl -fsS http://localhost:8080/api/v1/auth/login -H 'Content-Type: application/json' -d '{"email":"owner@courtbook.com","password":"Password123"}' | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
USER_TOKEN="$(curl -fsS http://localhost:8080/api/v1/auth/login -H 'Content-Type: application/json' -d '{"email":"customer@courtbook.com","password":"Password123"}' | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
```

Then check the Admin-only directory endpoint:

```sh
curl -sS -o /dev/null -w 'Admin: %{http_code}\n' -H "Authorization: Bearer $ADMIN_TOKEN" http://localhost:8080/api/v1/admin/users
curl -sS -o /dev/null -w 'Owner: %{http_code}\n' -H "Authorization: Bearer $OWNER_TOKEN" http://localhost:8080/api/v1/admin/users
curl -sS -o /dev/null -w 'Customer: %{http_code}\n' -H "Authorization: Bearer $USER_TOKEN" http://localhost:8080/api/v1/admin/users
```

Expected: Admin `200`, Owner `403`, Customer `403`. For an existing Compose database, apply the seed command above before logging in. The UI route guard is useful for navigation, but the HTTP results verify backend authorization.

## Roles and JWT

Roles are `CUSTOMER`, `OWNER`, and `ADMIN`. Public registration and Google sign-in create `CUSTOMER` users only. Customer Web accepts `CUSTOMER`; Management Web accepts `OWNER` and `ADMIN`.

JWT uses `HS256`. Claims:

```json
{
  "sub": "42",
  "role": "CUSTOMER",
  "full_name": "CourtBook Customer",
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

### Admin: List Owners

`GET /api/v1/admin/owners?offset=0&limit=50&is_active=true&q=owner` — `ADMIN` only; requires Bearer token. Returns the same public user fields as the user list, restricted to role `OWNER`.

### Admin: Get User

`GET /api/v1/admin/users/{user_id}` — `ADMIN` only; requires Bearer token.

**200:** public user object. **401/403:** invalid token or role. **404:** user not found.

### Admin: Update User Status

`PATCH /api/v1/admin/users/{user_id}/status` — `ADMIN` only; requires Bearer token.

**Request**

```json
{"is_active":false}
```

**200:** updated public user object. **401/403:** invalid token or role. **404:** user not found. **409:** administrator cannot deactivate their own account or deactivate the last active administrator. **422:** invalid body.

### Admin: Update User Role

`PATCH /api/v1/admin/users/{user_id}/role` — `ADMIN` only; requires Bearer token.

**Request**

```json
{"role":"OWNER"}
```

Allowed roles: `CUSTOMER`, `OWNER`, `ADMIN`.

**200:** updated public user object. **401/403:** invalid token or role. **404:** user not found. **409:** administrator cannot demote their own account or demote the last active administrator. **422:** invalid body or role.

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
| `JWT_SECRET_KEY` | Shared signing key; configure the same value securely for token consumers. Never commit the value. |
| `JWT_ALGORITHM` | Must be `HS256`. |
| `AUTH_JWT_ISSUER` | JWT issuer; default `sport-court-auth`. |
| `AUTH_JWT_TTL_SECONDS` | JWT lifetime in seconds; default `3600`. |
| `DATABASE_URL` | Auth database connection; Compose supplies the MySQL `auth_db` URL. |
| `AUTH_CORS_ORIGINS` | Comma-separated allowed browser origins; defaults to `*` for team integration. |
| `GOOGLE_CLIENT_ID` | Optional public Google OAuth client ID; requires authorized web origin. |
| `AUTH_SEED_ADMIN_EMAIL`, `AUTH_SEED_ADMIN_PASSWORD`, `AUTH_SEED_ADMIN_NAME` | Optional first-run Admin bootstrap; no default credentials. |

## Integration items to confirm

- **TV3:** use the shared `JWT_SECRET_KEY`; Auth issues HS256 tokens with numeric-string `sub`, uppercase `role`, `full_name`, and `email` claims. Configure Booking and Payment with the same value.
- **TV2:** confirm Owner-to-Venue ownership contract. Auth stores the `OWNER` role but does not own venue associations.
- **TV2 / integration lead:** route `/api/v1/auth/*`, `/api/v1/users/*`, `/api/v1/admin/users/*`, and `/api/v1/admin/owners/*` to Auth. Local direct Auth port is `8001`.
- **Google setup:** provide/configure a valid `GOOGLE_CLIENT_ID` and authorized origin, then run a real Google login test.
- **TV1:** execute the Auth test plan and record real Pass/Fail evidence; the plan itself is not test evidence.
