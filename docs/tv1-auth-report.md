# TV1 — Auth/User Service Report Section

## Requirements

| ID | Requirement | Acceptance condition |
|---|---|---|
| AUTH-FR-01 | A visitor can register a Customer account with name, email, and password. | New public registrations always receive `CUSTOMER`; invalid input is rejected and duplicate email returns 409. |
| AUTH-FR-02 | A registered user can sign in with email and password. | Valid active account receives a signed JWT; wrong, unknown, or inactive account is denied. |
| AUTH-FR-03 | A user can sign in with Google Identity Services. | Auth verifies the ID token against the configured client ID and requires a verified email; new Google accounts receive `CUSTOMER`. |
| AUTH-FR-04 | A signed-in user can read and update their own profile. | Profile routes require a valid token and only update the token subject's account. |
| AUTH-FR-05 | Services can identify the authenticated user and role. | HS256 JWT contains `sub`, `role`, `email`, `iat`, `exp`, and `iss`; token contract is shared with Booking and Payment. |
| AUTH-FR-06 | Admin can manage user and Owner accounts. | Admin-only routes list/filter/read users and Owners, set role, and activate/deactivate accounts. |
| AUTH-FR-07 | Account status or role changes revoke old access. | Auth reloads the current account on protected requests and rejects inactive accounts or JWTs with stale roles. |

## Use cases

| Use case | Actor | Main flow | Relevant errors |
|---|---|---|---|
| Register | Visitor | Submit name/email/password; Auth creates a Customer and returns token/profile. | 409 duplicate email; 422 invalid input; 503 signing key unavailable. |
| Sign in | Customer, Owner, Admin | Submit credentials; Auth checks password and active status; frontend routes by returned role. | 401 invalid/inactive; 503 token configuration unavailable. |
| Google sign-in | Visitor | Browser receives Google credential; Auth verifies it and returns the same token/profile contract. | 401 invalid/unverified credential; 403 inactive account; 503 OAuth not configured. |
| View/update profile | Signed-in user | Read or patch the current user's name and phone. | 401 missing/invalid/revoked token; 422 invalid profile. |
| Manage accounts | Admin | Filter/read accounts, grant/revoke Owner/Admin role, activate/deactivate. | 403 non-Admin; 404 unknown ID; 409 protected self/last-admin transition. |

## Design

Auth owns `auth_db` and the `users` table. The schema stores a unique email, profile fields, PBKDF2-HMAC-SHA256 password salt/hash, optional Google subject, one of `CUSTOMER`/`OWNER`/`ADMIN`, active and email-verified flags, and timestamps. Credential material is excluded from every public user response. See the [Auth ERD](diagrams/Auth_ERD.dot) and [API contract](auth.api.md).

Other services receive identity through the agreed JWT claims; they do not read `auth_db`. A Customer is created through public registration. Owner status is granted by an Admin; it is not selectable at registration. Admin bootstrap is opt-in through environment variables and creates no default credential.

## Implementation

- Backend: `services/auth-service/main.py`; FastAPI health, register, login, Google config/login, current profile, Admin user/Owner APIs, JWT issuance/verification, and role/status enforcement.
- Database: `database/auth/001_create_auth_schema.sql`; local team test users are in `database/auth/002_seed_demo_users.sql` and are **development-only**.
- Customer UI: `frontend/customer/sign-in.html`, `frontend/customer/account.html`, and `frontend/assets/js/tv1-auth.js`.
- Shared Owner/Admin UI: `frontend/management/index.html` and `frontend/management/assets/js/app.js`; sign-in routes by the role returned from Auth, Settings updates the signed-in user's profile, and Admin Users & Owners calls Auth APIs.
- Management API adapter: `frontend/management/assets/js/api.js` and `frontend/management/assets/js/admin-api.js`.
- Public Auth API: `/health`, `/docs`, and `/openapi.json` are available from the running service.

Frontend route hiding is for navigation only. Auth's backend checks are authoritative; Customer and Owner tokens cannot call Admin user-management routes.

## Verification results

Run: `services/auth-service/.venv/bin/python -m pytest tests -q` on Python 3.14.8, 2026-11-28.

**PASS — 17 tests** using FastAPI TestClient and isolated temporary SQLite databases. Coverage includes health, Customer-only registration (including a submitted privileged-role field), validation/duplicate email, login, JWT claims, missing/tampered/expired tokens, profile update, Admin list/detail and credential redaction, Customer/Owner denial from Admin routes, role-change token revocation, inactive-account token revocation, self-demotion/deactivation safeguards, unconfigured Google OAuth behavior, Google account linking by verified email, rejection of a mismatched linked Google subject, and stable account lookup after a Google email change. The successful Google claim tests stub Google's verification response; they do not verify a real Google credential.

These are isolated service tests. They do not prove MySQL operation, successful Google OAuth, browser behavior, shared-secret acceptance by Booking/Payment, or live end-to-end Login → Search → Booking → Payment → QR. Those checks remain pending integration with TV2/TV3 and valid Google OAuth configuration. UI Preview screenshots are sample-data evidence only and are not authorization evidence.
