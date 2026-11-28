# TV1 Auth/User Service Contract

Auth Service owns user identity, credentials, profile, role and active status. It uses the separate MySQL `auth_db`; other services reference numeric user IDs without cross-database foreign keys. Roles are `CUSTOMER`, `OWNER` and `ADMIN`.

## Runtime and integration

- Direct service and Swagger: `http://localhost:8001` and `/docs`.
- Docker Compose service name: `auth-service`; internal URL: `http://auth-service:8001`.
- MySQL URL is supplied as `DATABASE_URL`; Compose initializes the schema from `database/auth/*.sql`.
- JWT uses `JWT_SECRET_KEY` and `JWT_ALGORITHM=HS256`. Booking and Payment must use the same secret and read the `sub`, `role`, and `email` claims. Tokens also include `full_name`, `iat`, `exp`, and `iss`.
- Auth creates CUSTOMER accounts through public registration and Google sign-in. An Admin can change a user's role. The Auth role does not create a Court venue or prove venue ownership.
- Browser requests use relative `/api/v1/...` paths through Nginx Gateway at port 8080.

## Endpoints

| Method and path | Access | Behavior |
|---|---|---|
| `GET /health` | Public | Auth and database health |
| `POST /api/v1/auth/register` | Public | Create a CUSTOMER account and issue a token |
| `POST /api/v1/auth/login` | Public | Verify password and issue a token |
| `POST /api/v1/auth/google` | Public | Verify Google Identity Services credential; disabled until `GOOGLE_CLIENT_ID` is configured |
| `GET /api/v1/auth/config` | Public | Return only the public Google client ID and enabled state |
| `GET /api/v1/users/me` | Signed-in user | Return current public profile |
| `PATCH /api/v1/users/me` | Signed-in user | Update name and optional Vietnamese mobile phone |
| `GET /api/v1/admin/users` | Admin | Filter and page through users with `offset`, `limit`, `role`, `is_active`, and `q` |
| `GET /api/v1/admin/users/{user_id}` | Admin | Read a public user record |
| `PATCH /api/v1/admin/users/{user_id}/status` | Admin | Activate/deactivate; cannot deactivate self or the last active Admin |
| `PATCH /api/v1/admin/users/{user_id}/role` | Admin | Set `CUSTOMER`, `OWNER`, or `ADMIN`; cannot demote self or the last active Admin |

Passwords use PBKDF2-HMAC-SHA256 with a per-user random salt. Password hashes, salts and Google subject IDs are never returned. Deactivated users and users whose role changed cannot reuse old tokens. Auth does not create default accounts at runtime; optional Admin bootstrap requires both `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD`. For local team testing only, MySQL initialization includes three accounts from `database/auth/002_seed_demo_users.sql`; never use this seed in production.

## Browser session

The shared session is stored in `localStorage` as `access_token`, `user_role`, and `user_info`. Customer sign-in/register lives at `frontend/customer/sign-in.html`; the customer account page is `frontend/customer/account.html`. Management Web uses the same token for Owner and Admin accounts. The browser adapter applies a 30-minute local session limit; JWT lifetime defaults to 3600 seconds.

## Settings

- Required shared settings: `JWT_SECRET_KEY`, `JWT_ALGORITHM=HS256`, and MySQL `DATABASE_URL`.
- Optional: `AUTH_JWT_ISSUER`, `AUTH_JWT_TTL_SECONDS`, `AUTH_CORS_ORIGINS`, `GOOGLE_CLIENT_ID`, and Admin bootstrap fields.
- Local service values are in `services/auth-service/.env.example`. Do not commit real secrets.

## Local development

1. Start MySQL and initialize `database/auth/001_create_auth_schema.sql` into `auth_db`.
2. Copy `services/auth-service/.env.example` to `services/auth-service/.env` and set a random shared `JWT_SECRET_KEY`.
3. Install `services/auth-service/requirements.txt` and run Uvicorn from `services/auth-service` on port `8001`.

Google sign-in needs a valid client ID and authorized browser origin. Cross-service JWT acceptance depends on Booking and Payment using the same secret and claim names.
