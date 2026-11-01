# TV3 API Contract v2 — Booking and Payment

This contract describes routes registered by the TV3 Booking and Payment FastAPI applications, with behavior checked against their routers, schemas, dependencies, and tests. `IMPLEMENTED` means the route and local service behavior exist; it does not claim a live cross-service integration. `PARTIAL` means the route exists but depends on an unavailable or unverified integration. `BLOCKED` means current production behavior intentionally fails closed or cannot complete. `PROPOSED` is reserved for an unimplemented external contract. TV1/TV2 integrations are not claimed as complete. JSON examples omit nullable fields unless relevant.

## Deployment and database ownership

| Service | Port | Database |
|---|---:|---|
| Auth (TV1) | 8000 (proposal) | `soa_court_auth_db` |
| Court (TV2) | 8003 (proposal) | `soa_court_db` |
| Booking (TV3) | 8001 | `soa_court_booking_db` |
| Payment (TV3) | 8002 | `soa_court_payment_db` |

Each service owns its database. IDs referring to another service (for example `bookings.customer_id`, `bookings.venue_id`, `payments.booking_id`) are logical references; there are no cross-service foreign keys.

## Authentication and common behavior

- Customer, Owner, and Admin operations require `Authorization: Bearer <JWT>`. Current TV3 code verifies HS256 signatures, numeric `sub`, `exp`, optional `nbf`, and a configured role claim (`CUSTOMER`, `OWNER`, `ADMIN`). TV1 has not confirmed these claims, so this is provisional. Missing JWT configuration returns 503; missing/invalid bearer credentials return 401; wrong role/resource access returns 403 (some payment lookups use 404 to conceal another customer's resource).
- Internal routes require `X-Internal-Token`. The shared token and internal paths are TV3 assumptions, not a confirmed TV1/TV2 contract.
- A missing/unconfigured auth secret or internal token fails closed (503); invalid credentials return 401; wrong role or resource ownership returns 403.
- Paginated list routes accept `offset` (default 0) and `limit` (default 50, maximum 100).
- Validation errors use FastAPI's 422 response. Error bodies use `{"detail":"..."}` unless an endpoint specifies another format.
- `/health` reports process health only; it does not prove database or downstream service availability.

## Booking Service — port 8001

| Method and path | Access | Request | Success response | Errors / notes | Status |
|---|---|---|---|---|---|
| `GET /health` | Public; no auth | None | `200 {"status":"ok","service":"booking-service"}` | Process health only; no database check | IMPLEMENTED |
| `POST /api/v1/bookings` | Customer JWT | `{"slot_id":123}` | `201 BookingRead` | 401/403; 409 active duplicate/constraint conflict; 502 invalid/expired Court hold; 503 adapter unavailable. Creates `PENDING_PAYMENT`; expires hold at no later than 10 minutes. Requires TV2 hold contract. | PARTIAL |
| `GET /api/v1/bookings/me` | Customer JWT; own records | Query `offset` (default 0), `limit` (default 50, max 100) | `200 BookingRead[]` | 401/403; expired pending holds are changed to `EXPIRED` while listed | IMPLEMENTED |
| `GET /api/v1/bookings/{booking_id}` | Customer JWT (own booking), Admin JWT; Owner JWT requires verified venue ownership | None | `200 BookingRead` | 401/403; 404 missing; Owner request may return 503 while TV2 ownership integration is unavailable | PARTIAL |
| `POST /api/v1/bookings/{booking_id}/cancel` | Customer JWT; own booking | None | `200 {"booking":BookingRead,"refund_issued":false}` | 401/403; 404 missing; 409 unless confirmed and paid, within 30 minutes of payment, before start, and not checked in. No refund. | IMPLEMENTED |
| `POST /api/v1/bookings/{booking_id}/qr` | Customer JWT; own booking | None | `200 {"booking_id":1,"qr_payload":"<one-time random token>","issued_at":"..."}` | 401/403; 404 missing; 409 unless confirmed or QR already used. Stores SHA-256 hash only; unused QR can be rotated. | IMPLEMENTED |
| `POST /api/v1/owner/check-ins` | Owner JWT; verified ownership of submitted venue | `{"venue_id":3,"qr_token":"<token>"}` | `200 {"booking_id":1,"status":"CHECKED_IN","checked_in_at":"..."}` | 401/403; 404 invalid QR/booking; 409 cancelled, unconfirmed, used, outside window, or concurrent state change; 503 ownership adapter unavailable. Window: 30 minutes before start through booking end inclusive. | PARTIAL |
| `GET /api/v1/owner/bookings` | Owner JWT; must be scoped to verified venues | Query `offset` (default 0), `limit` (default 50, max 100) | Intended `200 BookingRead[]` | 401/403; current ownership adapter fails closed with 503; handler has no implemented venue-scoped query and returns an empty list if the adapter unexpectedly succeeds | BLOCKED |
| `GET /api/v1/owner/revenue` | Owner JWT; verified venue ownership | Query `venue_id` (required), optional `date_from`, `date_to` (`YYYY-MM-DD`, inclusive) | `200 {venue_id,date_from,date_to,currency,successful_booking_count,total_revenue}` | 401/403; 422 invalid range; 503 ownership adapter unavailable. Sums one booking row per paid, non-cancelled booking in `CONFIRMED`, `CHECKED_IN`, or `COMPLETED`; filters use `paid_at`. | BLOCKED |
| `GET /api/v1/admin/bookings` | Admin JWT | Query `offset` (default 0), `limit` (default 50, max 100) | `200 BookingRead[]` | 401/403 | IMPLEMENTED |
| `GET /api/v1/admin/check-ins` | Admin JWT | Query `offset` (default 0), `limit` (default 50, max 100), optional `result=SUCCESS\|FAILED`, `date_from`, `date_to` (datetime) | `200 CheckinAuditRead[]`: `id`, nullable `booking_id`, nullable `venue_id`, `result`, `reason`, `checked_at` | 401/403; 422 invalid range. Reads `checkin_logs`; venue is joined where identifiable. QR token/hash omitted. | IMPLEMENTED |
| `GET /internal/bookings/{booking_id}/payment-context` | `X-Internal-Token`; service-to-service only | None | `200 {"booking_id":1,"customer_id":2,"total_amount":"120000.00","status":"PENDING_PAYMENT","hold_expires_at":"..."}` | 401 invalid token; 503 token unconfigured; 404 missing. Expired holds become `EXPIRED` when read. | IMPLEMENTED (TV3 contract; cross-service config unverified) |
| `POST /internal/bookings/{booking_id}/payment-result` | `X-Internal-Token`; service-to-service only | `{"payment_id":12,"status":"SUCCESS","paid_at":"..."}` (`status`: `SUCCESS` or `FAILED`) | `200 {"status":"CONFIRMED","email_status":"SUCCESS"}`; other actual outcomes include `CHECKED_IN`, `CONFIRMATION_PENDING`, `PENDING_PAYMENT`, and `EXPIRED` | 401 invalid token; 503 token unconfigured; 404 missing; 409 success cannot be accepted; 422 unsupported status. FAILED preserves a live hold as `PENDING_PAYMENT`; SUCCESS is saved as `CONFIRMATION_PENDING` before Court confirm. Confirmation email is attempted only after `CONFIRMED`. | IMPLEMENTED (TV3 contract; Court dependency partial) |

`BookingRead` contains `id`, `booking_code`, `customer_id`, `venue_id`, `court_id`, `slot_id`, `hold_id`, `start_time`, `end_time`, `total_amount`, `status`, `hold_expires_at`, and nullable `paid_at`, `confirmed_at`, `cancelled_at`. The database additionally stores `checked_in_at`, `completed_at`, `customer_email`, and `court_name` snapshots.

### Booking ↔ Court provisional adapter contract

TV3 currently expects `POST /internal/holds` with `slot_id` and authenticated `customer_id`; its response is expected to include `hold_id`, `venue_id`, `court_id`, `slot_id`, `start_time`, `end_time`, `total_amount`, `hold_expires_at`, and optionally `court_name`. It expects `POST /internal/holds/{hold_id}/confirm` and `/release`. TV2 has not confirmed these paths, fields, authentication, or error semantics. The adapter fails closed when unavailable; tests replace it with a fake.

The Court hold/confirm/release URLs described above are `PROPOSED` adapter expectations only. No Court API route is implemented or verified in this repository; TV2 must confirm paths, payloads, authentication, and error semantics.

## Payment Service — port 8002

| Method and path | Access | Request | Success response | Errors / notes | Status |
|---|---|---|---|---|---|
| `GET /health` | Public; no auth | None | `200 {"status":"ok","service":"payment-service"}` | Process health only; no database check | IMPLEMENTED |
| `POST /api/v1/payments` | Customer JWT | Header `Idempotency-Key` (1–100 chars); body `{"booking_id":123,"method":"MOCK"}` (`method` optional, defaults to `MOCK`; choices `MOCK`, `VNPAY`) | `201 PaymentResult` containing PaymentRead | 401/403; 409 duplicate booking/key or changed payload; 502 invalid amount from Booking; Booking adapter may return 403/404/409/503. Amount/customer come from Booking, never client. One payment per booking. | PARTIAL (Booking adapter required) |
| `POST /api/v1/payments/{payment_id}/simulate` | Owning Customer JWT; MOCK only | Header `Idempotency-Key`; body `{"result":"SUCCESS"}` or `{"result":"FAILED","failure_reason":"..."}` | `200 PaymentResult` with payment, attempt number and optional notification status | 401/403; 404 missing; 409 VNPAY, already successful, invalid retry/state, changed idempotency payload; SUCCESS is committed with outbox before Booking notification. | IMPLEMENTED (MOCK path; Booking notification may remain pending) |
| `POST /api/v1/payments/{payment_id}/vnpay/create-url` | Owning Customer JWT | Header `Idempotency-Key`; no body | `200 {"payment_id":1,"attempt_no":1,"txn_ref":"...","payment_url":"https://...","status":"PENDING"}` | 401/403; 404 missing; 409 wrong method/success/pending attempt/key conflict/ineligible booking; 503 Sandbox config incomplete. Creates an attempt; pending attempt blocks another until callback. | PARTIAL (Sandbox credentials/callback E2E not verified) |
| `GET /api/v1/payments/vnpay/return` | Public browser return; VNPay signature verified | VNPay query parameters | `303` to configured frontend with only `booking_id` and `vnpay_return=1`, or display-only JSON if no frontend URL | 400 invalid signature/merchant/amount; 404 unknown transaction/payment. Never changes payment state; frontend must fetch current status. | IMPLEMENTED (callback handler; live Sandbox unverified) |
| `GET /api/v1/payments/vnpay/ipn` | Public VNPay callback; HMAC signature and merchant verified | VNPay query parameters | `200 {"RspCode":"00","Message":"Confirm Success"}` when persisted | VNPay codes: `02` duplicate result; `97` invalid signature/merchant; `01` unknown order; `04` amount mismatch; `99` missing configuration/result, invalid payment date, or handled integrity persistence error. Success and outbox commit before Booking notification. | PARTIAL (handler implemented; live Sandbox unverified) |
| `GET /api/v1/payments/{payment_id}` | Customer JWT (own payment) or Admin JWT | None | `200 PaymentRead` | 401/403; 404 missing | IMPLEMENTED |
| `GET /api/v1/payments/by-booking/{booking_id}` | Customer JWT; own payment only | None | `200 PaymentByBookingRead` (`PaymentRead` plus safe attempt number/result/time summaries) | 401/403; 404 missing or not owned to avoid revealing existence. Gateway references, response metadata, failure detail, and idempotency keys omitted. | IMPLEMENTED |
| `GET /api/v1/admin/payments` | Admin JWT | Query `offset` (default 0), `limit` (default 50, max 100) | `200 PaymentRead[]` | 401/403 | IMPLEMENTED |
| `POST /internal/payments/{payment_id}/notify-booking` | `X-Internal-Token`; service-to-service only | None | `200 {"payment_id":1,"notification_status":"SENT","attempts":1}` | 401 invalid token; 503 token unconfigured; 404 payment missing/not successful; 409 outbox row missing. Retry reuses outbox and does not create an attempt. | IMPLEMENTED (TV3 internal route) |

`PaymentRead` contains `id`, `payment_code`, `booking_id`, `customer_id`, `amount`, `method`, `status`, and nullable `paid_at`. Initiation and each attempt use separate idempotency keys; same key and same payload replays, while a changed payload returns 409. A successful payment cannot receive more attempts. Failed retries require Booking to still report `PENDING_PAYMENT` with an unexpired hold and the same amount. Payment states used by code include `PENDING`, `FAILED`, and `SUCCESS`; attempt results include `PENDING`, `FAILED`, and `SUCCESS`. VNPay Return is not proof of payment: verified IPN controls durable Payment state, and frontend return status is fetched from Payment and Booking APIs.

### Payment modes, retry, and outbox behavior

- `MOCK` uses `POST /api/v1/payments/{payment_id}/simulate`; it is a development simulation, not a bank transaction. First failed attempt can be retried only while Booking still has an eligible hold and unchanged amount. A successful payment is terminal.
- `VNPAY` uses `POST .../vnpay/create-url`, VNPay's browser Return, and signed IPN. A pending gateway attempt blocks a second attempt. A signed failure permits a new attempt subject to the same live Booking hold and amount rules.
- Initiation and attempt idempotency are independent. Same key plus same request replays the prior result; same key plus changed request returns 409. Database uniqueness and row locking protect concurrent requests.
- On success, Payment state and `payment_notifications` outbox row are persisted before contacting Booking. If Booking is unavailable or returns an unrecognized/non-final outcome, outbox status remains `PENDING`; retry is available through the internal notify route. Booking returns `CONFIRMATION_PENDING` when Court confirmation is unavailable and only sends its confirmation email after it reaches `CONFIRMED`.

### VNPay callback configuration

The configured `VNPAY_RETURN_URL` and `VNPAY_IPN_URL` must resolve to the two `GET` paths above. IPN must be publicly reachable over HTTPS (for local development, use a temporary HTTPS tunnel and set its forwarded URL in local configuration). The Return URL is browser-facing and display-only; IPN is the state-changing signed callback. The integration remains Sandbox-only and is not considered E2E verified until an actual test transaction and callback have been observed.

## Cross-service Booking–Payment contract

Payment calls Booking `GET /internal/bookings/{booking_id}/payment-context` with `X-Internal-Token`. Booking returns HTTP 200 with `booking_id`, `customer_id`, decimal `total_amount`, `status`, and `hold_expires_at`; missing booking returns 404. Payment uses this response to verify ownership, eligibility, and amount.

After durable success, Payment calls Booking `POST /internal/bookings/{booking_id}/payment-result` with `X-Internal-Token` and JSON `{"payment_id":12,"status":"SUCCESS","paid_at":"..."}`. `paid_at` is nullable/optional. For a valid success, Booking returns HTTP 200 with `status` (normally `CONFIRMED`, or `CONFIRMATION_PENDING` if Court confirmation fails); a repeated callback for an already checked-in booking can return `CHECKED_IN`. It may also include `email_status` or `court_confirmation`. For failure, Booking returns HTTP 200 with `status` (`PENDING_PAYMENT` if the hold is live, otherwise `EXPIRED`). Booking returns 404 for missing booking, 409 for a success that cannot be accepted, and 422 for unsupported status. Payment treats only `CONFIRMED` as `SENT`; other results remain `PENDING` for retry. Both services authenticate this call with the same configured internal token header. The route/schema pairing is implemented in TV3; deployed URLs, token distribution, and TV2 confirmation are not verified.

The reverse route `POST /internal/payments/{payment_id}/notify-booking` is also registered and protected by the internal token. It retries Payment's persisted outbox notification; Booking does not call this route in the current implementation. It is a retry/operations endpoint, not the primary callback path.

## Contract reconciliation and unconfirmed dependencies

The initial proposal's `GET /api/v1/bookings/{id}/qr` is implemented as `POST /api/v1/bookings/{booking_id}/qr` because the operation issues/rotates a credential. Its `POST /api/v1/checkins/verify` is implemented as `POST /api/v1/owner/check-ins`, which verifies ownership and consumes the QR as a check-in. This v2 contract documents the implementation and does not silently preserve the old paths.

The proposal's `booking_db` and `payment_db` labels are stale; use the four database names in the ownership table. `payment_notifications` was added by migration 003; VNPay attempt fields by migration 004; Booking's nullable `customer_email` and `court_name` snapshots by migration 005. Admin check-in audit reads the existing `checkin_logs` table; no schema change is required. Do not infer routes for Auth/Court from this contract.

TV1 must confirm JWT signature algorithm/key distribution, subject format, role claim, role values, and the verified email claim. TV2 must confirm hold/confirm/release and venue-ownership APIs. Those Court calls are `PROPOSED` adapter contracts only; they are not routes implemented by this repository's TV3 services. No source or documentation owned by TV1/TV2 was changed. Automated adapter tests use fakes and are not cross-service integration evidence.
