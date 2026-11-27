# Team Integration Test Checklist

**Status:** Test plan only; all cases start as NOT TESTED.
**Last reviewed:** 2026-11-28

Use disposable test accounts and data. Record actual date, branch/commit, environment, sanitized request/response, and evidence link when executed. Never include tokens or secrets. Test levels: **unit** tests one component; **API** tests one service endpoint; **service integration** crosses services; **UI integration** exercises the browser handoff; **full E2E** exercises Gateway, services, and persistence.

## 1. Authentication

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| AUTH-01 | Fresh Auth test database; register then log in a Customer | 201/200, CUSTOMER profile and JWT with expected claims | TV1 | API | NOT TESTED |
| AUTH-02 | Call Booking and Payment protected endpoints with Auth-issued token | Both accept shared HS256 key, sub, role, exp, and matching issuer settings | TV1 + TV3 | Service integration | NOT TESTED |
| AUTH-03 | Call protected APIs without token, expired token, bad signature, or wrong role | 401 for missing/invalid; 403 for authenticated disallowed role | TV1 + TV2 + TV3 | API | NOT TESTED |
| AUTH-04 | Deactivate or change role for a test account, then use its prior token in Auth and TV3 | Auth revokes on next protected request; record current TV3 stateless-token behavior and agreed acceptable window | TV1 + TV3 | Service integration | NOT TESTED |
| AUTH-05 | Navigate from Customer Booking page while signed out; sign in and resume | Safe approved next path restored; no token in URL; requires sign-in page present in integrated branch | TV1 + TV3 | UI integration | NOT TESTED |
| AUTH-06 | Sign in through Management and inspect shared session consumed by TV1/TV3 pages | Agreed localStorage session is available; current separate Management session mismatch resolved | TV1 + TV2 + TV3 | UI integration | NOT TESTED |

## 2. Customer Court selection

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| COURT-01 | Call GET sports and venues through Gateway | Real active API records render; empty response shows honest empty state | TV2 | API / UI integration | NOT TESTED |
| COURT-02 | Open active venue detail and missing/inactive venue detail | Current Court response renders; missing venue shows 404/not-found, no fabricated data | TV2 | API / UI integration | NOT TESTED |
| COURT-03 | Request court slots for valid date, invalid date, missing court, maintenance court | Slot array or actual validation/not-found/maintenance error is rendered accurately | TV2 | API | NOT TESTED |
| COURT-04 | Select AVAILABLE slot; load TV3 bridge before TV2 page script | TV3Navigation.startBookingForSlot receives real positive slot_id and opens Checkout | TV2 + TV3 | UI integration | NOT TESTED |
| COURT-05 | Select a slot that became held/confirmed after display | Booking hold returns conflict; UI asks user to select another slot and shows no success | TV2 + TV3 | Service integration | NOT TESTED |

## 3. Booking creation

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| BOOK-01 | Authenticated Customer posts real slot_id to POST /api/v1/bookings | 201 PENDING_PAYMENT; identity from JWT and amount/times from Court hold | TV3 + TV2 | Service integration | NOT TESTED |
| BOOK-02 | Inspect Court hold request and response | POST by slot_id, body hold_minutes 10, shared internal header; response parsed against actual schema | TV3 + TV2 | Service integration | NOT TESTED |
| BOOK-03 | Hold missing, unavailable, malformed, timed out, or Court unavailable | Correct 404/409/502/503 behavior; no false successful booking; release compensation attempted where applicable | TV3 + TV2 | Service integration | NOT TESTED |
| BOOK-04 | Two Customers request the same slot concurrently | At most one active booking succeeds; Court remains authoritative | TV3 + TV2 | Service integration | NOT TESTED |
| BOOK-05 | Create as Owner/Admin or omit/alter Customer token | 403 for wrong role; 401 for missing/invalid token; no booking row | TV1 + TV3 | API | NOT TESTED |

## 4. Payment and confirmation

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| PAY-01 | Create payment for eligible pending booking with idempotency key | Payment amount/customer match internal Booking data; duplicate same request replays same payment | TV3 | API / service integration | NOT TESTED |
| PAY-02 | Submit MOCK failure and retry while hold remains live | Payment failure recorded; retry uses distinct attempt key and same payment; no duplicate payment | TV3 | API | NOT TESTED |
| PAY-03 | Submit MOCK success with Court confirm success | Payment SUCCESS persisted; Court confirm by slot_id; Booking becomes CONFIRMED afterward | TV3 + TV2 | Service integration | NOT TESTED |
| PAY-04 | Submit MOCK success while Court confirm returns error | Payment remains SUCCESS; Booking stays CONFIRMATION_PENDING; retry does not create another payment | TV3 + TV2 | Service integration | NOT TESTED |
| PAY-05 | Duplicate payment callback/success attempt | Idempotent behavior; one Payment/outbox per booking; no duplicate Booking | TV3 | API | NOT TESTED |
| PAY-06 | Booking callback response is empty, invalid JSON, non-object, missing/invalid status | PaymentNotification remains PENDING with attempt/error recorded; Payment remains SUCCESS | TV3 | Unit / API | NOT TESTED |
| PAY-07 | Booking acknowledges CONFIRMED or CHECKED_IN but returns email_status FAILED | PaymentNotification is SENT because Booking processed callback; EmailLog remains separate delivery state | TV3 | Unit / service integration | NOT TESTED |
| PAY-08 | Exercise Payment internal retry endpoint after pending callback | Existing Payment/outbox reused; attempts increment; no new Payment attempt; no worker is presumed | TV3 | API | NOT TESTED |
| PAY-09 | VNPay return and signed IPN | Return is display-only; verified IPN controls durable state and duplicate IPN is idempotent | TV3 | Service integration | NOT TESTED |

## 5. Booking history, detail, cancellation, QR

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| CUST-01 | Customer opens own booking history and detail | Only own rows/details returned; loading/empty/error states match API | TV3 | UI integration | NOT TESTED |
| CUST-02 | Customer accesses another user’s booking | Backend returns 403/404 per endpoint contract; no UI-only authorization | TV3 | API | NOT TESTED |
| CUST-03 | Try cancellation when confirmed, paid within 30 minutes, before start, not checked in | Court release succeeds before Booking becomes CANCELLED; refund_issued false | TV3 + TV2 | Service integration | NOT TESTED |
| CUST-04 | Try cancellation after window/start, unconfirmed, or after check-in | 409; Booking remains unchanged | TV3 | API | NOT TESTED |
| CUST-05 | Issue QR for confirmed booking, then issue again before use | Raw token returned once; only hash persisted; unused token can be rotated | TV3 | API | NOT TESTED |
| CUST-06 | Issue QR for pending/cancelled booking or reissue used QR | 409; no usable QR is created | TV3 | API | NOT TESTED |

## 6. Owner booking management

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| OWNER-01 | OWNER has bookings across multiple venues with mocked/live Court ownership | Only positively verified owned venues contribute records | TV3 + TV2 | API / service integration | NOT TESTED |
| OWNER-02 | Verify venue ownership is queried once per distinct candidate venue and list pagination follows filtering | No duplicate Court calls per venue; offset/limit apply after ownership filtering | TV3 | Unit / API | NOT TESTED |
| OWNER-03 | Court returns is_owner=false or venue 404 for one candidate | That venue contributes no records; valid owned venues still can | TV3 + TV2 | Service integration | NOT TESTED |
| OWNER-04 | Court returns 403, 5xx, timeout, malformed response or other unverifiable result | Request fails closed; no successful empty list and no unauthorized booking leakage | TV3 + TV2 | Service integration | NOT TESTED |
| OWNER-05 | Non-Owner or unauthenticated caller opens Owner bookings/detail/revenue | 401 or 403; no rows disclosed | TV1 + TV3 | API | NOT TESTED |
| OWNER-06 | Owner opens Booking detail or revenue for a venue not owned | Backend ownership check denies; frontend filtering is not relied on | TV3 + TV2 | Service integration | NOT TESTED |

## 7. QR check-in

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| QR-01 | Confirmed booking, valid Owner, correct venue, within allowed time; scan token | 200 CHECKED_IN; Booking transition and audit row persist | TV3 + TV2 | Service integration / UI integration | NOT TESTED |
| QR-02 | Scan same token twice or submit concurrent scans | First valid scan may succeed once; later/concurrent duplicate is rejected; no second transition | TV3 | API | NOT TESTED |
| QR-03 | Scan invalid token, wrong venue, unowned venue, non-Owner, or unconfirmed booking | Actual 404/403/409 behavior; no check-in success | TV3 + TV2 | API | NOT TESTED |
| QR-04 | Test before allowed window, exactly 30 minutes before, at booking end, and after end | Enforce window from 30 minutes before start until strictly before end | TV3 | Unit / API | NOT TESTED |
| QR-05 | Exercise TV3-owned webcam, camera-denied, scanner-unavailable, manual token entry and result UI | TV3 scanner UI reports camera/scanner errors and displays the backend result; no success is shown without API confirmation | TV3 (TV2 for shared Gateway/shell issues) | UI integration | NOT TESTED |
| QR-06 | Review Admin check-in audit | Filters and audit fields work; no raw QR token or hash exposed | TV3 | API / UI integration | NOT TESTED |

## 8. Admin monitoring

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| ADMIN-01 | Admin requests Booking list with pagination | BookingRead rows returned; other roles receive 403 | TV3 | API | NOT TESTED |
| ADMIN-02 | Admin filters check-in audit by result/date | Only matching audit rows returned with safe fields | TV3 | API | NOT TESTED |
| ADMIN-03 | Admin views payments | PaymentRead rows through Payment Gateway path; non-Admin rejected | TV3 | API | NOT TESTED |
| ADMIN-04 | Admin reviews user/owner and venues/courts | Auth/User functions route to TV1; Court functions route to TV2; no duplicate ownership | TV1 + TV2 + TV3 | UI integration | NOT TESTED |

## 9. Docker, Gateway and database

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| DEPLOY-01 | Start agreed stack in disposable environment and inspect health | Ports 8080/8001/8002/8003/8004 reachable as agreed; DB health is distinct from process health | TV2 + all | Full E2E | NOT TESTED |
| DEPLOY-02 | Request Auth, Court, Booking, Payment routes through Gateway | Correct upstream selected; Authorization forwarded; public path retained | TV2 + all | Service integration | NOT TESTED |
| DEPLOY-03 | Request internal route through Gateway | Gateway blocks it; service-to-service call on Docker network still requires internal token | TV2 + service owners | Service integration | NOT TESTED |
| DEPLOY-04 | Initialize all four service databases (Auth, Court, Booking, Payment) with their own SQL/init source on fresh disposable volumes | Four services use four independent databases; each service schema loads in its own DB; no cross-service foreign keys | TV1 + TV2 + TV3 | Full E2E | NOT TESTED |
| DEPLOY-05 | Restart with an existing DB volume after schema file changes | Confirm scripts are not assumed to rerun; use separately reviewed upgrade plan | TV2 + service owner | Full E2E | NOT TESTED |
| DEPLOY-06 | Stop a downstream service and call through Gateway | Bounded timeout and expected 502/504 error; no false application success | TV2 + affected owner | Service integration | NOT TESTED |

## 10. Full end-to-end regression

| ID | Preconditions and steps | Expected result | Owner | Level | Actual status |
|---|---|---|---|---|---|
| E2E-01 | Fresh disposable environment; Customer login → search → select → booking → mock success → history/detail → QR → Owner check-in | Full workflow persists across Auth, Court, Booking and Payment; QR is consumed once; all displayed states match responses | TV1 + TV2 + TV3 | Full E2E | NOT TESTED |
| E2E-02 | Repeat with unavailable slot, payment failure, confirmation failure, email failure and expired hold | Correct errors/pending states; payment is not rolled back by callback/email failure; no false CONFIRMED state | TV2 + TV3 | Full E2E | NOT TESTED |
| E2E-03 | Repeat with Owner/Admin unauthorized access attempts | Backend blocks every unauthorized resource access and UI shows correct 401/403 behavior | TV1 + TV2 + TV3 | Full E2E | NOT TESTED |

## Evidence record template

For each executed test, record test ID; date; branch and commit; environment; sanitized account/fixture identifiers; exact steps; expected and actual result; response status; screenshot or log path; whether the result is mock, browser, service integration, or full E2E; owner; follow-up issue. Do not mark PASS without evidence.
