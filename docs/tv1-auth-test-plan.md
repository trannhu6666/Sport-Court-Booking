# TV1 Auth/User Test Plan

Run against a fresh Auth database. Record actual response, environment, date and evidence when executed. API examples and browser screenshots are not execution evidence.

| ID | Scenario | Expected result | Evidence |
|---|---|---|---|
| AUTH-01 | GET /health with database available | 200, Auth and DB healthy | Pending run |
| AUTH-02 | Register valid email/password | 201, numeric user ID, CUSTOMER role and token | Pending run |
| AUTH-03 | Register same email with different case | 409; only one identity | Pending run |
| AUTH-04 | Invalid email or password shorter than 8 chars | 422; no account | Pending run |
| AUTH-05 | Login with valid credentials | 200; JWT has numeric sub, role and exp | Pending run |
| AUTH-06 | Wrong password, unknown email or inactive account | Same 401 response | Pending run |
| AUTH-07 | Call /api/v1/users/me without token or with altered/expired token | 401 | Pending run |
| AUTH-08 | Read/update own profile | 200; submitted fields change | Pending run |
| AUTH-09 | CUSTOMER accesses Admin user list/status route | 403 | Pending run |
| AUTH-10 | Admin lists, reads and deactivates account | 200; no credential material in response | Pending run |
| AUTH-11 | Admin deactivates self | 409; Admin remains active | Pending run |
| AUTH-12 | Deactivated user reuses issued token | 401 | Pending run |
| AUTH-13 | Google sign-in with client unconfigured | 503; no account created | Pending run |
| AUTH-14 | Valid/invalid/expired/wrong-audience Google credential | Valid 200; invalid 401 | Pending Google credentials |
| AUTH-15 | Send Auth token to Booking and Payment | Both accept HS256 token and read sub, role, email | Pending real integration |
| AUTH-16 | Account page sign-in then protected Booking request | Adapter sends Bearer token; token absent from URL | Pending browser integration |

Auth independently owns health, register/login, JWT, profile, RBAC and Admin user operations. Owner provisioning and venue association await Court ownership confirmation. Google tests need configured project credentials. Booking/Payment token acceptance and end-to-end booking require the other services; fakes are not cross-service evidence.
