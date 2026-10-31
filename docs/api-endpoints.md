# TV3 API Contract v2 — Booking and Payment

This contract describes the routes currently implemented in the TV3 Booking and Payment FastAPI services. It is not a claim that TV1 or TV2 integration has been completed. JSON examples omit fields that are nullable unless relevant.

## Deployment and database ownership

| Service | Port | Database |
|---|---:|---|
| Auth (TV1) | 8000 (proposal) | `soa_court_auth_db` |
| Court (TV2) | 8003 (proposal) | `soa_court_db` |
| Booking (TV3) | 8001 | `soa_court_booking_db` |
| Payment (TV3) | 8002 | `soa_court_payment_db` |

Each service owns its database. IDs referring to another service (for example `bookings.customer_id`, `bookings.venue_id`, `payments.booking_id`) are logical references; there are no cross-service foreign keys.

## Authentication and common behavior

- Customer, Owner, and Admin operations require `Authorization: Bearer <JWT>`. Current TV3 code verifies HS256 signatures, numeric `sub`, `exp`, optional `nbf`, and a configured role claim (`CUSTOMER`, `OWNER`, `ADMIN`). TV1 has not confirmed these claims, so this is provisional.
- Internal routes require `X-Internal-Token`. The shared token and internal paths are TV3 assumptions, not a confirmed TV1/TV2 contract.
- A missing/unconfigured auth secret or internal token fails closed (503); invalid credentials return 401; wrong role or resource ownership returns 403.
- Paginated list routes accept `offset` (default 0) and `limit` (default 50, maximum 100).
- Validation errors use FastAPI's 422 response. Error bodies use `{"detail":"..."}` unless an endpoint specifies another format.
- `/health` reports process health only; it does not prove database or downstream service availability.

## Booking Service — port 8001

| Method and path | Access | Request | Success response | Errors / notes |
|---|---|---|---|---|
| `GET /health` | Public | None | `200 {"status":"ok","service":"booking-service"}` | Process health only |
| `POST /api/v1/bookings` | Customer | `{"slot_id":123}` | `201 BookingRead` | 403 wrong role; 409 active duplicate/constraint conflict; 502 invalid or expired Court hold response; 503 Court adapter unavailable |
| `GET /api/v1/bookings/me` | Customer | Query `offset`, `limit` | `200 BookingRead[]` | 403 wrong role |
| `GET /api/v1/bookings/{booking_id}` | Customer/Admin; Owner path currently depends on TV2 ownership adapter | None | `200 BookingRead` | 403 unauthorized/ownership; 404 missing; 503 ownership contract unavailable |
| `POST /api/v1/bookings/{booking_id}/cancel` | Owning Customer | None | `200 {"booking":BookingRead,"refund_issued":false}` | 403 wrong customer/role; 404 missing; 409 not confirmed/paid, already checked in, after 30 minutes, or at/after start. No refund is issued. |
| `POST /api/v1/bookings/{booking_id}/qr` | Owning Customer | None | `200 {"booking_id":1,"qr_payload":"<one-time random token>","issued_at":"..."}` | 403 wrong customer/role; 404 missing; 409 not confirmed or QR already consumed. Only SHA-256 token hash is persisted. Reissue rotates the unused token. |
| `POST /api/v1/owner/check-ins` | Owner | `{"venue_id":3,"qr_token":"<token>"}` | `200 {"booking_id":1,"status":"CHECKED_IN","checked_in_at":"..."}` | 403 wrong role/venue; 404 invalid QR/booking; 409 cancelled, not confirmed, used QR, outside check-in window, or race; 503 ownership adapter unavailable. Window: start−30 minutes through booking end inclusive. |
| `GET /api/v1/owner/bookings` | Owner | Query `offset`, `limit` | `200 BookingRead[]` only if ownership adapter is available | 403 wrong role; currently fails closed with 503 pending TV2 venue ownership contract; does not return unscoped data |
| `GET /api/v1/owner/revenue` | Owner plus server-side venue ownership check | Query `venue_id` (required), optional `date_from`, `date_to` (`YYYY-MM-DD`, inclusive) | `200 {venue_id,date_from,date_to,currency,successful_booking_count,total_revenue}` | 403 wrong role/venue; 422 invalid range; 503 ownership contract unavailable. Sums one Booking row only when paid, not cancelled and in `CONFIRMED`, `CHECKED_IN` or `COMPLETED`; date filters apply to `paid_at`. Production remains fail-closed until TV2 ownership contract is configured. |
| `GET /api/v1/admin/bookings` | Admin | Query `offset`, `limit` | `200 BookingRead[]` | 403 wrong role |
| `GET /api/v1/admin/check-ins` | Admin | Query `offset` (default 0), `limit` (default 50, max 100), optional `result=SUCCESS\|FAILED`, `date_from`, `date_to` (datetime) | `200 CheckinAuditRead[]`: `id`, nullable `booking_id`, nullable `venue_id`, `result`, `reason`, `checked_at` | 403 wrong role; 422 invalid range. Reads existing `checkin_logs`; venue is joined from Booking where identifiable. QR token/hash are never returned. |
| `GET /internal/bookings/{booking_id}/payment-context` | Internal token | None | `200 {"booking_id":1,"customer_id":2,"total_amount":"120000.00","status":"PENDING_PAYMENT","hold_expires_at":"..."}` | 401 invalid token; 503 token unconfigured; 404 missing. Expired holds are transitioned to `EXPIRED` when read. |
| `POST /internal/bookings/{booking_id}/payment-result` | Internal token | `{"payment_id":12,"status":"SUCCESS","paid_at":"..."}` (`status`: `SUCCESS` or `FAILED`) | `200 {"status":"CONFIRMED","email_status":"SUCCESS"}`; Court confirmation failure returns `{"status":"CONFIRMATION_PENDING","court_confirmation":"RETRY_REQUIRED"}` | 401/503 internal auth; 404 missing; 409 payment cannot be accepted; 422 unsupported status. FAILED leaves an unexpired hold `PENDING_PAYMENT`; expired hold becomes `EXPIRED`. SUCCESS is durably set to `CONFIRMATION_PENDING` before Court confirm. Email is attempted only after `CONFIRMED`. |

`BookingRead` contains `id`, `booking_code`, `customer_id`, `venue_id`, `court_id`, `slot_id`, `hold_id`, `start_time`, `end_time`, `total_amount`, `status`, `hold_expires_at`, and nullable `paid_at`, `confirmed_at`, `cancelled_at`. The database additionally stores `checked_in_at`, `completed_at`, `customer_email`, and `court_name` snapshots.

### Booking ↔ Court provisional adapter contract

TV3 currently expects `POST /internal/holds` with `slot_id` and authenticated `customer_id`; its response is expected to include `hold_id`, `venue_id`, `court_id`, `slot_id`, `start_time`, `end_time`, `total_amount`, `hold_expires_at`, and optionally `court_name`. It expects `POST /internal/holds/{hold_id}/confirm` and `/release`. TV2 has not confirmed these paths, fields, authentication, or error semantics. The adapter fails closed when unavailable; tests replace it with a fake.

## Payment Service — port 8002

| Method and path | Access | Request | Success response | Errors / notes |
|---|---|---|---|---|
| `GET /health` | Public | None | `200 {"status":"ok","service":"payment-service"}` | Process health only |
| `POST /api/v1/payments` | Customer | Header `Idempotency-Key`; body `{"booking_id":123,"method":"MOCK"}` (`method` optional, default `MOCK`; choices `MOCK`, `VNPAY`) | `201 {"payment":{"id":1,"payment_code":"...","booking_id":123,"customer_id":2,"amount":"120000.00","method":"MOCK","status":"PENDING","paid_at":null},"attempt_no":null,"notification_status":null}` | 401/403; 409 duplicate booking/key or changed payload; 502/503 Booking adapter unavailable/ineligible. Amount and customer are obtained from Booking, never client-supplied. |
| `POST /api/v1/payments/{payment_id}/simulate` | Owning Customer; MOCK only | Header `Idempotency-Key`; body `{"result":"SUCCESS"}` or `{"result":"FAILED","failure_reason":"..."}` | `200 PaymentResult` (`payment`, `attempt_no`, optionally `notification_status`) | 401/403; 404 missing; 409 VNPAY method, successful payment, invalid retry/state, or idempotency conflict; 503 Booking notification stays in outbox for retry |
| `POST /api/v1/payments/{payment_id}/vnpay/create-url` | Owning Customer | Header `Idempotency-Key`; no body | `200 {"payment_id":1,"attempt_no":1,"txn_ref":"...","payment_url":"https://...","status":"PENDING"}` | 401/403; 404 missing; 409 wrong method/success/pending attempt/key conflict/ineligible booking; 503 sandbox settings incomplete. Only Sandbox URL should be configured for this task. |
| `GET /api/v1/payments/vnpay/return` | Public signed browser return | VNPay query parameters | Verifies signature, merchant, transaction reference and amount; if optional `VNPAY_FRONTEND_RETURN_URL` is set, responds `303` with only `booking_id` and `vnpay_return=1`; otherwise display-only JSON | 400 invalid signature/merchant/amount; 404 unknown transaction. Does not update payment state; frontend fetches Payment and Booking status. |
| `GET /api/v1/payments/vnpay/ipn` | Public signed VNPay server callback | VNPay query parameters | `200 {"RspCode":"00","Message":"Confirm Success"}` | VNPay codes: `02` duplicate result; `97` invalid signature/merchant; `01` unknown order; `04` amount mismatch; `99` config/result/persistence error. Idempotent callback records a result once. Successful payment and outbox row commit before Booking notification. |
| `GET /api/v1/payments/{payment_id}` | Owning Customer/Admin | None | `200 PaymentRead` | 401/403; 404 missing |
| `GET /api/v1/payments/by-booking/{booking_id}` | Owning Customer | None | `200 PaymentByBookingRead` (`PaymentRead` plus safe attempt summaries: number, result and attempt time) | 403 wrong role; 404 missing or not owned (same response to avoid existence disclosure). Gateway references, response metadata, failure details and idempotency keys are omitted. |
| `GET /api/v1/admin/payments` | Admin | Query `offset`, `limit` | `200 PaymentRead[]` | 401/403 |
| `POST /internal/payments/{payment_id}/notify-booking` | Internal token | None | `200 {"payment_id":1,"notification_status":"SENT","attempts":1}` | 401/503 internal auth; 404 no successful payment; 409 missing outbox row. Retry does not create a payment attempt. |

`PaymentRead` contains `id`, `payment_code`, `booking_id`, `customer_id`, `amount`, `method`, `status`, and nullable `paid_at`. Initiation and each attempt use separate idempotency keys; same key and same payload replays, while a changed payload returns 409. A successful payment cannot receive more attempts. Failed retries require Booking to still report an eligible live hold and the same amount. VNPay Return is not proof of payment: IPN controls durable Payment state, and frontend return status is fetched from Payment and Booking APIs.

### VNPay callback configuration

The configured `VNPAY_RETURN_URL` and `VNPAY_IPN_URL` must resolve to the two `GET` paths above. IPN must be publicly reachable over HTTPS (for local development, use a temporary HTTPS tunnel and set its forwarded URL in the local `.env`). The Return URL is browser-facing and display-only; IPN is the state-changing signed callback. The integration remains Sandbox-only and is not considered E2E verified until an actual test transaction and callback have been observed.

## Contract reconciliation and unconfirmed dependencies

The initial proposal's `GET /api/v1/bookings/{id}/qr` is implemented as `POST /api/v1/bookings/{booking_id}/qr` because the operation issues/rotates a credential. Its `POST /api/v1/checkins/verify` is implemented as `POST /api/v1/owner/check-ins`, which verifies ownership and consumes the QR as a check-in. This v2 contract documents the implementation and does not silently preserve the old paths.

The proposal's `booking_db` and `payment_db` labels are stale; use the four database names in the ownership table. `payment_notifications` was added by migration 003; VNPay attempt fields by migration 004; Booking's nullable `customer_email` and `court_name` snapshots by migration 005. Admin check-in audit reads the existing `checkin_logs` table; no schema change is required. Do not infer routes for Auth/Court from this contract.

TV1 must confirm JWT signature algorithm/key distribution, subject format, role claim, role values, and the email claim. TV2 must confirm hold/confirm/release and venue-ownership APIs. No source or documentation owned by TV1/TV2 was changed. Automated adapter tests use fakes and are not cross-service integration evidence.
