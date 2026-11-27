# Customer Booking and Payment Workflow — TV1, TV2 and TV3

**Status:** Backend/API paths source-reviewed; Customer UI handoff and live services are not E2E-tested.
**Last reviewed:** 2026-11-28

This guide follows the current TV2 Court routes and current TV3 Booking/Payment source. The TV2-to-TV3 screen contract is detailed in [customer-court-selection-tv2-tv3.md](customer-court-selection-tv2-tv3.md); that document is preserved and linked rather than copied here.

## 1. Workflow ownership

| Step | Owner | Current interface |
|---|---|---|
| Sign in | TV1 | Auth endpoints under /api/v1/auth; TV1 browser adapter and JWT |
| Browse/search venue and court | TV2 | Public Court APIs through Gateway |
| View venue/court and slot availability | TV2 | Public Court APIs through Gateway |
| Select available slot and hand off | TV2 → TV3 | TV3Navigation.startBookingForSlot(slotId) |
| Create booking and hold slot | TV3 Booking → TV2 Court | POST /api/v1/bookings, followed by internal Court hold |
| Initiate/complete payment | TV3 Payment | Payment API; MOCK simulation or configured VNPay |
| Confirm booking | TV3 Booking → TV2 Court | Internal payment-result callback triggers Court confirm |
| History/detail/cancel/QR | TV3 | Customer Booking API and pages |

The browser supplies a selected slot ID only. Booking derives customer ID from the verified JWT. The trusted Court hold response supplies venue, court, slot time and total amount. Never trust browser-supplied customer identity, price, or a displayed availability value as final.

## 2. Sign in and Court discovery

Auth is owned by TV1. Its current API returns an access token and public user object. The Customer Booking pages load the Auth adapter before the TV3 API client; see [Auth integration](auth-integration-tv1-tv2-tv3.md). The TV3 branch currently lacks the sign-in page referenced by its missing-token redirect, so the page handoff remains partial.

TV2 public Court API paths (Gateway prefix retained):

| Method and path | Inputs | Response/use | Access and errors |
|---|---|---|---|
| GET /api/v1/sports | None | Array of sports: id, name, status, created_at | Public in inspected Court router |
| GET /api/v1/venues | Optional keyword, location, sport_id | Array of active venues and court summaries | Public; no pagination in inspected source |
| GET /api/v1/venues/{venue_id}/courts | Venue ID | VenueOut with courts and media fields | Public; 404 missing/inactive venue |
| GET /api/v1/courts/{court_id}/slots?date=YYYY-MM-DD | Required date | Array of id, court_id, slot_date, start_time, end_time, status, hold_expires_at, version | Public; 404 missing/unavailable court, 400 maintenance, 422 invalid date |

Only offer a slot returned with status AVAILABLE. Availability can change after display; the later hold response is authoritative. Court CourtOut includes id, venue_id, sport_category_id, optional sport_name, name, price_per_hour, status and media. The slot listing does not establish a price that Booking should trust.

## 3. Slot handoff and Booking creation

TV2’s Court Time page must load frontend/assets/js/tv3-navigation.js before its own script and call window.TV3Navigation.startBookingForSlot(slot.id). The bridge validates a positive numeric slot ID, stores it in sessionStorage under tv3.selectedSlotId, and navigates to customer/booking-payment.html. It returns false if the ID or storage operation is invalid. Query-string slot_id is also accepted by TV3 Checkout.

TV3 Customer Checkout calls:

| Method and path | Request | Success response | Authorization/errors |
|---|---|---|---|
| POST /api/v1/bookings | {"slot_id":123} | 201 BookingRead: id, booking_code, customer_id, venue_id, court_id, slot_id, start_time, end_time, total_amount, status, hold_expires_at, paid_at, confirmed_at, cancelled_at | CUSTOMER JWT; 401 missing/invalid, 403 non-Customer, 404 Court slot missing, 409 slot unavailable/active duplicate, 502 invalid Court response/expired hold, 503 Court unavailable |

The Booking service calls TV2:

| Method and path | Request/authentication | Successful Court response fields | Error mapping |
|---|---|---|---|
| POST /internal/api/v1/slots/{slot_id}/hold | Body {"hold_minutes":10}; X-Internal-Token | slot_id, court_id, court_name, venue_id, venue_name, owner_id, slot_date, start_time, end_time, price_per_hour, total_amount, status, hold_expires_at, version | 404 missing slot; 409 unavailable/inactive/conflict; timeout/upstream or internal-auth failure is unavailable and Booking fails closed |
| POST /internal/api/v1/slots/{slot_id}/confirm | No body; X-Internal-Token | Same SlotInternalResponse schema with status CONFIRMED | 404 missing; 409 hold expired or state conflict; failure leaves Booking confirmation pending |
| POST /internal/api/v1/slots/{slot_id}/release | No body; X-Internal-Token | Same response schema; status AVAILABLE for released slot | 404 missing; unexpected/upstream failure is surfaced; cancellation does not commit if Court release fails |

TV3 adapter validates the response object and expected slot ID/status. The BookingRead response does not include court_name or venue_name even though Booking currently stores court_name internally; frontend presentation must not assume those fields are returned. The local Booking model retains a legacy hold_id field populated with the Booking code; it is not a Court-issued hold identifier and is not used for Court operations.

On successful creation, Booking is PENDING_PAYMENT and has a hold expiring no later than ten minutes after creation. Payment obtains amount/customer/eligibility from Booking’s internal payment-context endpoint, not from the browser.

## 4. Payment and confirmation

| Method and path | Request | Behavior | Access/errors |
|---|---|---|---|
| POST /api/v1/payments | {"booking_id":123,"method":"MOCK"} or method VNPAY; requires Idempotency-Key | Creates/reuses one Payment per Booking; amount and customer are obtained from Booking | CUSTOMER JWT; amount/eligibility failures may be 409/502/503 |
| POST /api/v1/payments/{payment_id}/simulate | {"result":"SUCCESS"} or {"result":"FAILED","failure_reason":"..."} plus Idempotency-Key | MOCK only; records attempt. Success is durably committed with a PENDING notification before notifying Booking | Owning Customer JWT; 409 for wrong payment mode, already successful payment, changed/reused key payload or ineligible Booking |
| POST /api/v1/payments/{payment_id}/vnpay/create-url | No body plus Idempotency-Key | Creates a VNPay Sandbox attempt and returns transaction reference and payment URL | Owning Customer JWT; requires sandbox configuration; route is implemented but live Sandbox not verified |
| GET /api/v1/payments/vnpay/return | VNPay signed query parameters | Browser return is display-only; it does not update payment state | Signature/merchant/amount are checked |
| GET /api/v1/payments/vnpay/ipn | Signed server callback query parameters | Verified IPN persists transaction result and then notifies Booking | Public callback route; signature and merchant checked; live Sandbox not verified |

Payment-to-Booking internal calls:

| Method and path | Purpose and response |
|---|---|
| GET /internal/bookings/{booking_id}/payment-context | X-Internal-Token; returns booking_id, customer_id, total_amount, status, hold_expires_at |
| POST /internal/bookings/{booking_id}/payment-result | X-Internal-Token; accepts payment_id, status SUCCESS or FAILED, and optional paid_at; returns Booking status and possibly email_status/court_confirmation |

For successful payment, Booking first saves CONFIRMATION_PENDING, then asks Court to confirm by slot_id. It becomes CONFIRMED only after Court returns the expected confirmed slot. Failure returns CONFIRMATION_PENDING with retry required. Repeated callback after CONFIRMED or CHECKED_IN does not create another booking/payment. Payment remains SUCCESS if its Booking callback cannot be processed.

| Status | Meaning in this flow |
|---|---|
| PENDING_PAYMENT | Booking created and Court hold is active; eligible for payment until the hold expires |
| CONFIRMATION_PENDING | Payment succeeded; Booking is saved, but Court confirmation is not yet acknowledged |
| CONFIRMED | Court confirmation succeeded; eligible for QR issuance |
| CHECKED_IN | Owner successfully consumed the QR within the check-in window |
| COMPLETED | A checked-in booking observed after its end time is marked completed during a Booking read |
| CANCELLED | Customer cancellation accepted after Court release |
| EXPIRED | Pending payment hold expired; release is attempted when the Booking service observes expiry |

Payment’s PaymentNotification status is distinct from Booking EmailLog delivery. SENT means Booking acknowledged processing the payment callback with status CONFIRMED or CHECKED_IN; email_status FAILED does not keep that callback notification pending. CONFIRMATION_PENDING, CANCELLED, EXPIRED, malformed responses and callback failures leave the Payment notification retryable as PENDING. This is a synchronous attempt plus an internal retry endpoint; no automatic retry worker is implemented. Booking email is attempted only after confirmation and does not roll back payment/booking when SMTP fails. A later repeated successful payment-result callback can retry a FAILED EmailLog, as covered by a mocked Booking test; because the Payment notification can already be SENT when email_status is FAILED, that email retry is not triggered by the normal Payment outbox retry path. No separate email retry endpoint/worker is implemented.

## 5. History, detail, cancellation, QR

| Method and path | Request/response | Rules |
|---|---|---|
| GET /api/v1/bookings/me | Query offset (default 0), limit (default 50, max 100) → BookingRead array | CUSTOMER JWT; only own bookings; reads may apply expiry/completion transitions |
| GET /api/v1/bookings/{booking_id} | BookingRead | Customer sees own booking; Admin may view any; Owner access requires backend venue ownership verification. Missing is 404; unauthorized owner/resource is 403; ownership upstream failure fails closed |
| POST /api/v1/bookings/{booking_id}/cancel | No body → booking and refund_issued=false | Own CUSTOMER booking only; must be CONFIRMED, paid, not checked in, within 30 minutes of payment and before start. Court release occurs before CANCELLED is committed; no refund is issued |
| POST /api/v1/bookings/{booking_id}/qr | No body → booking_id, one-time qr_payload, issued_at | Own CUSTOMER booking only; status must be CONFIRMED. Stores SHA-256 hash, returns raw token once; unused token can be rotated; used token cannot be reissued |

Booking check-in requires a valid issued QR, OWNER JWT, and Court-verified ownership for the submitted venue. The QR is single use. Current code permits check-in from 30 minutes before booking start until strictly before booking end. There is no QR-specific expiry timestamp in the inspected model; the time window applies to check-in.

## 6. Frontend and evidence status

TV3 Customer pages are my-bookings.html, booking-detail.html, booking-payment.html, booking-qr.html, and checkin-success.html. Their scripts load the Auth adapter before the API client and Customer page script. Protected API requests send Bearer tokens. The TV2 selection screen and invocation are not present in the inspected TV2 source revision; TV3 bridge and Checkout are present. No browser, live Gateway, Compose, or live Court/Booking/Payment E2E test is claimed by this guide.

For display details and exact TV2 handoff setup, see [the existing Customer slot-selection guide](customer-court-selection-tv2-tv3.md). Its statement that Checkout receives court and venue names must be reconciled against current BookingRead, which does not include court_name or venue_name.

## 7. Cross-member test evidence required

Use disposable test data and a non-shared test database. Keep each result NOT TESTED until executed and recorded. See [integration-test-checklist.md](integration-test-checklist.md) for IDs and preconditions.

- TV1 + TV3: real Auth-issued token accepted by Booking and Payment using the shared configuration.
- TV2 + TV3: selected available slot handoff, then real Court hold and Booking create through Gateway.
- TV3 + TV2: successful payment results in Court-confirmed slot and Booking CONFIRMED; simulated Court failure leaves CONFIRMATION_PENDING.
- TV3: repeated payment initiation/callback remains idempotent and does not create duplicate Payment/Booking.
- TV3 + TV2: cancellation releases Court slot only under documented cancellation conditions.
- TV3: confirmed booking issues QR; valid Owner scan checks in once; repeat, wrong venue, invalid token, and outside-window cases are rejected.
- TV1 + TV2 + TV3: Gateway routing, browser auth redirect, session behavior, and all states are tested in the shared deployment.
