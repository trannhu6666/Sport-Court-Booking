# TV1 Auth/User Test Plan

Run against a fresh Auth database. Record actual response, environment, date and evidence when executed. API examples and browser screenshots are not execution evidence.

| ID | Scenario | Expected result | Evidence |
|---|---|---|---|
| AUTH-01 | GET /health with database available | 200, Auth and DB healthy | PASS — isolated SQLite TestClient |
| AUTH-02 | Register valid email/password | 201, numeric user ID, CUSTOMER role and token | PASS — role and JWT claims asserted |
| AUTH-03 | Register same email with different case | 409; only one identity | PASS — isolated SQLite TestClient |
| AUTH-04 | Invalid email, blank name, or password shorter than 8 chars | 422; no account | PASS — validation cases asserted |
| AUTH-05 | Login with valid credentials | 200; JWT has numeric sub, role and exp | PASS — isolated SQLite TestClient |
| AUTH-06 | Wrong password, unknown email or inactive account | Same 401 response | PASS — wrong/unknown response equality; inactive login also returns 401 |
| AUTH-07 | Call /api/v1/users/me without token or with altered/expired/role-stale token | 401 | PASS — missing, signature-tampered, expired, and role-changed tokens |
| AUTH-08 | Read/update own profile | 200; submitted fields change | PASS — own profile and Vietnamese phone normalization |
| AUTH-09 | CUSTOMER or OWNER accesses Admin user list | 403 | PASS — both roles denied |
| AUTH-10 | Admin lists, reads, promotes and deactivates accounts | 200; no credential material in response | PASS — list/detail/role/status; detail excludes password salt/hash and Google subject |
| AUTH-11 | Admin attempts self-demotion/deactivation | 409; Admin remains active | PASS — self safeguards asserted; concurrent-admin race not tested |
| AUTH-12 | Deactivated user reuses issued token | 401 | PASS — token revoked after deactivation |
| AUTH-13 | Google sign-in with client unconfigured | 503; no account created | PASS — unconfigured behavior |
| AUTH-14 | Valid/invalid/expired/wrong-audience Google credential | Valid 200; invalid 401 | PENDING — requires Google project credentials and authorized origin |
| AUTH-15 | Send Auth token to Booking and Payment | Both accept HS256 token and read sub, role, email | PENDING — live cross-service integration |
| AUTH-16 | Account page sign-in then protected Booking request | Adapter sends Bearer token; token absent from URL | PENDING — browser integration |
| AUTH-17 | Attempt to set OWNER/ADMIN during public registration | Account is still created as CUSTOMER | PASS — role injection ignored |
| AUTH-18 | Google account subject changes email or conflicts with another linked identity | Keep one account by stable Google subject; reject a different subject for a linked email | PASS — mocked verified Google claims; real Google verification remains pending |

Run recorded 2026-11-28 with `services/auth-service/.venv/bin/pytest -q` (Python 3.14.8): 17 passed. These are isolated SQLite API tests, not MySQL, browser, or E2E evidence. Auth independently owns health, register/login, JWT, profile, RBAC and Admin user operations. Owner account role can be granted by Admin; venue association depends on the Court service. Google credential validation needs configured project credentials. Booking/Payment token acceptance and end-to-end booking require the other live services; fakes are not cross-service evidence.

Live MySQL smoke check recorded 2026-11-28 after applying the demo seed to the existing local Compose volume: Admin, Owner, and Customer login each returned 200; `GET /api/v1/admin/users` returned 200 for Admin and 403 for Owner and Customer. This verifies live Auth/MySQL login and Admin RBAC only; it is not browser evidence or cross-service E2E evidence.
