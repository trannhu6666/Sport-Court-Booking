# Owner and Admin Booking Management and QR Check-in

**Status:** TV3 endpoint and UI source reviewed; TV3's scanner ownership is confirmed; live authorization and browser integration remain unverified.
**Last reviewed:** 2026-11-28

## 1. Ownership boundary

TV3 owns Booking lifecycle, Payment, QR generation/validation/check-in logic, Owner Bookings, Booking Detail, the QR Check-in webcam/scanner UI, camera permission/error behavior, and result UI. This is the confirmed team assignment from the detailed task allocation and the latest team decision. The Proposal's broader TV2 Owner-interface wording is retained as source history; it does not leave the scanner assignment pending. See [team-ui-ownership.md](team-ui-ownership.md).

TV2 owns Court and Schedule rules, Gateway, and assigned venue/court Owner screens. Auth identity/roles are owned by TV1. Backend authorization remains authoritative for every Owner operation.

Court schedule supports Owner batch creation at `POST /api/v1/owner/courts/{court_id}/slots` and editing a single slot at `PUT /api/v1/owner/slots/{slot_id}`. The edit endpoint verifies venue ownership and accepts only unheld `AVAILABLE` slots; date/time edits must be in the future and cannot overlap another slot. It never changes a slot's availability state. Admin venue/court create and edit routes are under `/api/v1/admin`; assigning a new Venue requires Court to verify through Auth that the supplied account is an active Owner. These route changes have unit/API tests but have not been verified against running services or in a browser.

## 2. Owner Booking APIs

These public paths are routed by the inspected TV2 Gateway to Booking Service. Protected calls require Authorization: Bearer <JWT>.

| Method and path | Access and request | Success response | Authorization and error behavior |
|---|---|---|---|
| GET /api/v1/owner/bookings?offset=0&limit=50 | OWNER; all-owned-venue list; no required venue_id | BookingRead array; limit max 100 | Owner ID comes from principal. TV3 examines distinct booking venue IDs and calls Court ownership once per distinct venue before filtering/pagination. Court 404 venue is excluded; is_owner=false is excluded; 401/403, 5xx, timeout, malformed or unverifiable ownership result fails safely, not as an empty successful list |
| GET /api/v1/bookings/{booking_id} | OWNER may view only if Court confirms ownership; no request body | BookingRead | Court 404/mismatched owner denies; unavailable verification fails closed |
| POST /api/v1/owner/bookings/{booking_id}/complete | OWNER; no body | BookingRead with `COMPLETED` and `completed_at` | Court ownership is verified server-side. Only `CHECKED_IN` can transition; repeated request for an already completed Booking returns its current record. No Admin completion route is exposed. |
| POST /api/v1/owner/bookings/walk-in | OWNER; `Idempotency-Key`; slot_ids, guest_name, guest_phone, optional guest_email | BookingRead in `PENDING_PAYMENT`; Court-derived slot prices and shared HOLD expiry | Owner comes from JWT. Booking verifies the selected venue with Court and rejects mixed/unavailable selections. No account is created for the guest. |
| POST /api/v1/owner/bookings/{booking_id}/offline-payment | OWNER; `Idempotency-Key`; method `CASH` or `BANK_TRANSFER` | Booking, PaymentRead, notification status | Only for the Owner's walk-in Booking. This records actual money received; Booking confirmation depends on Payment callback and Court confirmation. |
| POST /api/v1/owner/bookings/{booking_id}/cancel | OWNER; no body | `BookingCancelResult`, `refund_issued=false` | Backend verifies ownership and cancellation eligibility. Confirmed multi-slot sessions are released by Court before Booking becomes CANCELLED; no refund is automatic. |
| POST /api/v1/owner/bookings/{booking_id}/qr | OWNER; no body | `BookingQRResult`, one-time QR payload | Ownership verified by backend; only CONFIRMED Bookings are eligible. An unused QR can be rotated; a consumed QR cannot be reissued. |
| GET /api/v1/payments/owner/revenue?venue_id={id}&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD | OWNER; venue_id required; dates optional/inclusive by paid_at | venue_id, date range, currency, successful_payment_count, total_revenue | Payment Service asks Booking to verify venue scope; counts only SUCCESS Payment rows with `paid_at`. |
| GET /api/v1/payments/owner/list?venue_id={id}&status=SUCCESS&offset=0&limit=50 | OWNER; venue scope verified by Booking | PaymentRead array | UI uses this transaction ledger alongside the summary and filters to SUCCESS for the revenue report. |
| GET /api/v1/owner/revenue?venue_id={id}&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD | OWNER; legacy Booking summary | Booking-level count/value, filters use `paid_at` | This remains in source but Management's revenue report uses Payment Service, which is authoritative for transactions. |
| POST /api/v1/owner/check-ins | OWNER; JSON {"venue_id":3,"qr_token":"<raw one-time token>"} | booking_id, status CHECKED_IN, checked_in_at | Ownership checked by backend against Court; never authorize from a browser-selected venue ID alone |

Current Owner list behavior uses actual Booking.venue_id and does not join to Court database tables. Pagination is applied after ownership filtering. Each candidate venue is verified once per request; ownership is not cached. Booking completion is recorded by Booking Service after the Owner completes a checked-in record; time-based auto-completion remains available when reads observe a checked-in booking past its end. Automated tests use mocked Court calls, not a live Court service. Backend source and tests should be reviewed with the implementation.

## 3. Court ownership endpoint

TV2’s Court route is:

| Method and path | Header/query | Response | Errors |
|---|---|---|---|
| GET /internal/api/v1/venues/{venue_id}/ownership?owner_id={owner_id} | X-Internal-Token; owner_id required | {"venue_id":3,"owner_id":7,"is_owner":true} | 404 venue absent; invalid/missing internal token is rejected (TV2 dependency returns 403); upstream failures are not positive authorization |

TV3 derives owner_id only from the validated JWT principal. A false ownership response is an authorization denial. 404 contributes no bookings to an Owner list. Court 403 for internal token, 5xx, timeout, malformed response or other unverifiable result is an upstream failure, not an ownership denial and not an empty list.

## 4. QR issuance, validation, and check-in

Customer QR issuance: POST /api/v1/bookings/{booking_id}/qr, Customer JWT, no body. It is allowed only for the customer’s CONFIRMED booking. Response includes booking_id, qr_payload, and issued_at. Booking stores only the SHA-256 hash. An unused QR can be replaced; a used QR cannot be reissued.

Owner verification: POST /api/v1/owner/check-ins with venue_id and raw qr_token. Backend validates:

1. OWNER role and token.
2. QR token hash exists and maps to a booking.
3. Court confirms the principal owns submitted venue_id and it matches the booking’s venue_id.
4. Booking status is CONFIRMED and QR has not already been used.
5. Current time is at least 30 minutes before start and strictly before booking end.
6. QR consumption and CONFIRMED → CHECKED_IN transition succeed atomically.

Expected failure behavior includes 401 missing/invalid token; 403 wrong role or venue ownership; 404 invalid QR/booking; 409 wrong state, already-used QR, outside check-in window, or concurrent state change; 503 if ownership cannot be verified. Check-in attempts are recorded in CheckinLog. Admin audit must not expose raw QR tokens or hashes.

The model has no QR expiration timestamp. The defined time-window restriction applies to check-in, not to an independently expiring QR credential. Do not describe the QR as time-expiring unless the data model and contract change by agreement.

## 5. Admin APIs and UI

TV3 Booking admin API paths routed through the Gateway:

| Method and path | Access | Response/use |
|---|---|---|
| GET /api/v1/admin/bookings?offset=0&limit=50 | ADMIN JWT | BookingRead array |
| GET /api/v1/admin/check-ins?offset=0&limit=50&result=SUCCESS&date_from=...&date_to=... | ADMIN JWT | Audit rows: id, booking_id, venue_id, result, reason, checked_at; filters optional |
| GET /api/v1/admin/payments?offset=0&limit=50 | ADMIN JWT | PaymentRead array; Payment Service |

Wrong role returns 403; invalid filters return 422. TV1 owns Admin user/owner account management. TV2 owns Admin venues/courts and related Court APIs. UI filters must reflect API-supported query parameters; client-side filtering is not authorization.

## 6. Email and payment-status separation

Booking’s EmailLog records confirmation email status (PENDING, SUCCESS, or FAILED). Email is attempted only after Booking is CONFIRMED, and a mail failure does not revert a successful Payment or confirmed Booking. A later repeated successful payment-result callback can retry a FAILED EmailLog; a mocked test covers this behavior. Payment’s PaymentNotification outbox tracks whether Booking processed the payment callback. SENT does not mean email was delivered, so an email failure does not keep the Payment outbox pending or trigger its normal retry path. No dedicated email retry worker/endpoint is present in the inspected Booking implementation.

## 7. Required team decisions and test evidence

| Decision/test | Responsible | Current status |
|---|---|---|
| Verify TV3 webcam/scanner UI, camera permission UX, and check-in result flow in browser | TV3; coordinate shared shell/Gateway changes with TV2 and TV1 if affected | NOT TESTED |
| Verify Management Owner token/session integration with TV1 Auth contract | TV1 + TV3; TV2 for Gateway/shared shell | MISMATCH in current source; live test NOT TESTED |
| Verify Owner list/detail/QR ownership with live Court internal endpoint | TV2 + TV3 | Mock tests exist; live service test NOT TESTED |
| Verify successful scan once and repeat scan rejection through browser and Gateway | TV2 + TV3 | NOT TESTED |
| Verify QR allowed-window boundaries and invalid/unconfirmed/cancelled booking errors | TV3; TV2 for live Court ownership | NOT TESTED here |
| Verify Admin booking/payment/check-in views with actual APIs | TV1 + TV3; TV2 Gateway | NOT TESTED |

Do not mark the feature complete based on preview/sample records, frontend-only filtering, or mocked ownership responses. Evidence should identify the service environment and use test accounts/venues without exposing credentials or personal data.
