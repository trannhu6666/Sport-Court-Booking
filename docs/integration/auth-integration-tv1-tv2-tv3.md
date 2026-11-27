# Authentication Integration — TV1, TV2 and TV3

**Status:** Source-reviewed; shared deployment and browser integration have not been run.
**Last reviewed:** 2026-11-28

## 1. Auth owner and service routes

TV1 owns identity, credentials, profile, account role/status, JWT issuance, and Google sign-in. The locally available TV1 ref 707238f contains Auth source, Dockerfile, requirements and SQL initialization source. The team handover and TV2 Compose expect Auth on container port 8001, service name auth-service, with its own auth_db.

Auth API routes confirmed in TV1 source:

| Method and path | Access | Request / response | Behavior and errors |
|---|---|---|---|
| GET /health | Public | Health object includes service/database state | 503 if Auth database unavailable |
| POST /api/v1/auth/register | Public | full_name, email, password → access_token, token_type, expires_in, public user | Creates CUSTOMER; 201; duplicate email 409; validation 422; missing signing key 503 |
| POST /api/v1/auth/login | Public | email, password → same token response | 401 for invalid credentials or inactive account |
| POST /api/v1/auth/google | Public | credential (Google Identity Services ID token) → token response | Google configuration/dependency may return 503; invalid/unverified credential 401; inactive account 403 |
| GET /api/v1/auth/config | Public | Returns google_enabled and public google_client_id | Does not return a Google client secret |
| GET /api/v1/users/me | Bearer JWT | Current public user | 401 if token is invalid, expired, revoked, or account unavailable |
| PATCH /api/v1/users/me | Bearer JWT | full_name and optional phone → updated public user | 422 for invalid input |
| GET /api/v1/admin/users and /api/v1/admin/owners | ADMIN JWT | Offset/limit and supported filters → public user array | 403 wrong role; query validation errors 422 |
| GET /api/v1/admin/users/{user_id} | ADMIN JWT | User ID → public user | 404 missing user |
| PATCH /api/v1/admin/users/{user_id}/status | ADMIN JWT | is_active boolean | 409 prevents disabling self or last active Admin |
| PATCH /api/v1/admin/users/{user_id}/role | ADMIN JWT | role CUSTOMER, OWNER, or ADMIN | 409 prevents self-demotion or demotion of last active Admin |

The public user response includes id, full_name, email, phone, role, is_active, email_verified and created_at. Password hashes, salts, and Google subject identifiers are not returned.

## 2. JWT contract observed in source

The team handover agrees on HS256, JWT_SECRET_KEY, JWT_ALGORITHM, and uppercase roles CUSTOMER, OWNER, ADMIN. TV1 Auth source:

- Reads the shared JWT_SECRET_KEY first and supports a legacy AUTH_JWT_SECRET fallback. It reads JWT_ALGORITHM and refuses an algorithm other than HS256.
- Issues claims sub (numeric user ID encoded as a string), role, full_name, email, iat, exp, and iss.
- Defaults issuer to sport-court-auth; issuer can be configured with AUTH_JWT_ISSUER.
- Does not issue an audience claim in the inspected code.
- Requires sub, role, exp, and iss when Auth itself validates a token. It also checks current database account status and role, so inactive users or users whose role changed cannot continue using their old tokens at Auth-protected routes.
- Configured/default Auth token lifetime is 3600 seconds; the browser adapter limits its local session duration to 30 minutes.

TV3’s current local Booking and Payment security code validates HS256 signature, expiry, issuer, sub and role; Booking also reads email if valid, while Payment does not require email. Neither service requires full_name or an audience claim. TV3 does not call Auth to recheck current account status or role on each request, so account disablement/role changes are not immediately reflected by TV3 until token expiry. TV2 Court verifies the configured signing key/algorithm and role, but the inspected Court dependency does not establish an issuer requirement. This verification-policy difference needs joint review; do not add audience or new required claims without team approval.

| Claim/config | Auth source | Booking source | Payment source | Integration note |
|---|---|---|---|---|
| Algorithm | HS256 only | HS256 only | HS256 only | Agrees with handover when the shared values match. |
| Secret | JWT_SECRET_KEY, legacy Auth fallback | JWT_SECRET_KEY | JWT_SECRET_KEY | Must be the same secure deployment value; never use separate per-service keys. |
| sub | Required numeric-string ID | Parsed as integer | Parsed as integer | Agrees. |
| role | CUSTOMER / OWNER / ADMIN | Required and allowlisted | Required and allowlisted | Agrees. |
| exp | Issued and required | Expiration checked | Expiration checked | Agrees. |
| iss | Issued and required by Auth; default sport-court-auth | Required, configured/default AUTH_JWT_ISSUER | Required, configured/default AUTH_JWT_ISSUER | Actual TV1/TV3 code requires it although handover omits it. Shared env/default must match. |
| email | Issued | Optional; validated and stored as booking email snapshot if present | Not consumed | Claim exists; not a TV3 authorization requirement. |
| full_name | Issued | Not required by principal | Not required by principal | UI/profile data must come from Auth profile API if needed. |
| aud | Not issued in inspected code | Not required | Not required | No audience contract is currently established. |

## 3. Browser session and API handling

TV1’s adapter file is frontend/assets/js/tv1-auth.js on the TV1 branch. It exposes window.AUTH and the compatibility alias window.TV1_AUTH. The adapter provides getAccessToken(), hasAccessToken(), getCurrentUser(), updateCurrentUser(), and clearSession(). It stores access_token, user_role, and JSON user_info in localStorage, plus an internal expiry timestamp key. A missing or locally expired token is cleared. Auth API requests use same-origin relative /api/v1/... paths.

TV3 Customer pages currently load tv1-auth.js, then tv3-api.js, then tv3-customer.js. The API adapter gets the token from window.AUTH.getAccessToken() and sends it as Authorization: Bearer. An HTTP 401 clears the Auth adapter session; 403 remains a permission error. Missing adapter/token shows a sign-in link.

The TV3 branch currently lacks frontend/customer/sign-in.html, even though the Customer API helper constructs that relative redirect. The TV1 branch has its Auth sign-in page. Confirm page path and copy/merge ownership with TV1 before asserting the redirect works in the integrated site.

Management is a separate mismatch: frontend/management/assets/js/api.js stores its token in sessionStorage["managementAccessToken"], while the team handover and TV1 adapter define shared localStorage keys. Its API client sends Bearer when that separate token is set, dispatches management:unauthorized after protected HTTP 401, and does not treat HTTP 403 as a session expiry. Management login/API routing works through Gateway paths, but shared sign-in/session reuse is not implemented by this client.

## 4. Gateway and internal authentication

The TV2 Nginx source routes:

| Prefix | Upstream | Browser path |
|---|---|---|
| /api/v1/auth/, /api/v1/users/, /api/v1/admin/users/, /api/v1/admin/owners/ | auth-service:8001 | Same prefix retained |
| Court public/Owner/Admin sports, venue, court, slot and review prefixes | court-service:8002 | Same prefix retained |
| /api/v1/bookings/, /api/v1/owner/bookings/, /api/v1/owner/check-ins/, /api/v1/owner/revenue/, /api/v1/admin/bookings/, /api/v1/admin/check-ins/ | booking-service:8003 | Same prefix retained |
| /api/v1/payments/, /api/v1/admin/payments/ | payment-service:8004 | Same prefix retained |

The Gateway forwards Authorization to upstream services and rejects external /internal and /api/v1/internal paths. TV2’s internal Court routes are protected by X-Internal-Token. Booking and Payment configuration reads INTERNAL_TOKEN and sends that header for service-to-service calls. Do not expose internal routes to browser code.

TV2 Compose consumes the root environment file and supplies a MySQL DATABASE_URL to Auth, Court, Booking and Payment. Compose/handover expects shared JWT_SECRET_KEY, JWT_ALGORITHM, and INTERNAL_TOKEN. Values are intentionally not reproduced here.

## 5. Database and account-state caveats

TV2 deployment configuration creates a MySQL auth-db and maps the Auth DATABASE_URL to that database. TV1 Auth code supports both MySQL and SQLite local development; its default connection URL is MySQL. The Auth integration documents describe MySQL as the project deployment database. Keep MySQL as the Compose integration choice unless the team explicitly approves a change.

Auth performs current-user/account-status validation against its own database. Booking and Payment validate signed claims locally and do not consult Auth per request. The token policy therefore differs across services after an Admin changes a role or disables an account. Confirm whether token expiry alone is the accepted cross-service revocation policy or whether a later shared revocation mechanism is needed.

## 6. Handoff and test cases

| ID | Owner | Test | Expected result | Evidence status |
|---|---|---|---|---|
| AUTH-I01 | TV1 | Register valid Customer; then login | 201/200, CUSTOMER profile and required JWT claims | NOT TESTED in this guide |
| AUTH-I02 | TV1 | Reuse token after account deactivation or role change at Auth | Auth protected route returns 401 | Source behavior exists; not run here |
| AUTH-I03 | TV1 + TV3 | Send Auth-issued token to Booking and Payment | Both accept same HS256 signature, sub, role, exp, and issuer settings | NOT TESTED live |
| AUTH-I04 | TV1 + TV2 | Send Auth-issued token to Court protected route | Court accepts same configured key/algorithm and role | NOT TESTED live |
| AUTH-I05 | TV1 + TV3 | Omit, alter, expire, or change role in token | 401 invalid/missing; 403 for valid disallowed role | Unit tests exist in respective branches; cross-service run NOT TESTED |
| AUTH-I06 | TV1 + TV3 | Use valid CUSTOMER JWT on Customer Booking page | Customer API request carries Bearer; protected request succeeds | Adapter source reviewed; browser NOT TESTED |
| AUTH-I07 | TV1 + TV3 | Load protected page without token or receive 401 | Session clears and user can reach agreed sign-in page with safe next path | Redirect code exists; sign-in page missing from TV3 tree; NOT TESTED |
| AUTH-I08 | TV1 + TV3 | Authenticated Customer calls Owner/Admin endpoint | 403; frontend shows permission error without clearing valid session | NOT TESTED browser |
| AUTH-I09 | TV1 + TV2 + TV3 | Inspect Management login and shared session | Agreed access_token/user_role/user_info session is available to authorized pages | BLOCKED by current separate Management session key |
| AUTH-I10 | TV1 + TV2 + TV3 | Start services via Compose with common settings | Each service verifies one shared JWT secret/algorithm and internal token | NOT TESTED; no Compose run in this review |
| AUTH-I11 | TV1 + TV3 | Verify profile name/email claim use | No consumer makes full_name mandatory; Booking uses email only if present and valid | Source-reviewed; no live profile run |
| AUTH-I12 | TV1 + TV2 + TV3 | Verify issuer mismatch behavior | Matching Auth issuer accepted; mismatch rejected consistently | TV3 requires issuer; Court behavior differs; agreement/test needed |

## 7. Open decisions

- **TV1:** confirm whether AUTH_JWT_ISSUER is a shared required setting across deployment and document it alongside agreed JWT settings.
- **TV1 + TV3:** agree token revocation window after account disablement or role update; Auth rechecks DB, TV3 does not.
- **TV1 + TV2 + TV3:** reconcile Management token storage with shared browser session contract, including exact login page, adapter interface, storage keys, redirect and 401/403 behavior.
- **TV1 + TV3:** confirm which branch supplies the Customer sign-in page and how it becomes available under the Gateway.
- **TV1 + TV2:** decide whether Court should validate JWT issuer consistently with Auth and TV3. No audience claim is currently implemented.
- **TV2:** confirm Compose environment names and secret injection are the final shared deployment contract; do not copy literal sample secret values from older docs.

## 8. Sources inspected

TV1 branch source: services/auth-service/main.py, services/auth-service/Dockerfile, services/auth-service/requirements.txt, database/auth/001_create_auth_schema.sql, docs/tv1-auth-contract.md, docs/auth.api.md, docs/tv1-auth-test-plan.md, frontend/assets/js/tv1-auth.js.

TV2 branch source: team_integration_notice.md, docker-compose.yml, gateway/nginx.conf, Court app/config.py, app/security.py, public/internal routers and schemas.

TV3 current source/worktree: Booking and Payment app/config.py, app/security.py, app/integrations.py; Customer tv1-auth.js, tv3-api.js, tv3-customer.js, HTML pages; Management assets/js/api.js.
