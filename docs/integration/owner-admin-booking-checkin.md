# Owner and Admin Booking Management and QR Check-in

**Status:** TV3 endpoint and UI source reviewed; camera ownership and live authorization remain unresolved/unverified.
**Last reviewed:** 2026-11-28

## 1. Ownership boundary

TV3 owns Booking lifecycle, Payment, QR generation/validation/check-in logic, and assigned Booking pages. The detailed task allocation lists Owner Bookings, Booking Detail, QR Check-in by webcam, and Revenue Summary under TV3. The proposal separately says TV3 owns QR logic while TV2 owns the Owner web interface. The UI split for camera/webcam, scanner component, camera permission/error behavior, and containing page is therefore **PENDING TEAM CONFIRMATION**. See [team-ui-ownership.md](team-ui-ownership.md). Do not duplicate or move the scanner without agreement.

TV2 owns Court and Schedule rules, Gateway, and assigned venue/court Owner screens. Auth identity/roles are owned by TV1. Backend authorization remains authoritative for every Owner operation.

## 2. Owner Booking APIs

These public paths are routed by the inspected TV2 Gateway to Booking Service. Protected calls require Authorization: Bearer <JWT>.

| Method and path | Access and request | Success response | Authorization and error behavior |
|---|---|---|---|
| GET /api/v1/owner/bookings?offset=0&limit=50 | OWNER; all-owned-venue list; no required venue_id | BookingRead array; limit max 100 | Owner ID comes from principal. TV3 examines distinct booking venue IDs and calls Court ownership once per distinct venue before filtering/pagination. Court 404 venue is excluded; is_owner=false is excluded; 401/403, 5xx, timeout, malformed or unverifiable ownership result fails safely, not as an empty successful list |
| GET /api/v1/bookings/{booking_id} | OWNER may view only if Court confirms ownership; no request body | BookingRead | Court 404/mismatched owner denies; unavailable verification fails closed |
| GET /api/v1/owner/revenue?venue_id={id}&date_from=YYYY-MM-DD&date_to=YYYY-MM-DD | OWNER; venue_id required; dates optional/inclusive by paid_at | venue_id, date range, currency, successful_booking_count, total_revenue | Court ownership verified by backend; unauthorized 403; upstream unavailable fails closed; date range invalid 422 |
| POST /api/v1/owner/check-ins | OWNER; JSON {"venue_id":3,"qr_token":"<raw one-time token>"} | booking_id, status CHECKED_IN, checked_in_at | Ownership checked by backend against Court; never authorize from a browser-selected venue ID alone |

Current Owner list behavior uses actual Booking.venue_id and does not join to Court database tables. Pagination is applied after ownership filtering. Each candidate venue is verified once per request; ownership is not cached. Automated tests use mocked Court calls, not a live Court service. Backend source and tests are in the current TV3 working tree and must be committed/reviewed separately from this documentation.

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
| Confirm webcam/camera scanner UI owner, camera permission UX, and integration boundary | TV2 + TV3; align with TV1 for shared layout/auth if affected | PENDING CONFIRMATION |
| Verify Management Owner token/session integration with TV1 Auth contract | TV1 + TV3; TV2 for Gateway/shared shell | MISMATCH in current source; live test NOT TESTED |
| Verify Owner list/detail/QR ownership with live Court internal endpoint | TV2 + TV3 | Mock tests exist; live service test NOT TESTED |
| Verify successful scan once and repeat scan rejection through browser and Gateway | TV2 + TV3 | NOT TESTED |
| Verify QR allowed-window boundaries and invalid/unconfirmed/cancelled booking errors | TV3; TV2 for live Court ownership | NOT TESTED here |
| Verify Admin booking/payment/check-in views with actual APIs | TV1 + TV3; TV2 Gateway | NOT TESTED |

Do not mark the feature complete based on preview/sample records, frontend-only filtering, or mocked ownership responses. Evidence should identify the service environment and use test accounts/venues without exposing credentials or personal data.
