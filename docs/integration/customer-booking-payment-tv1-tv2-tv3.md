# Customer Booking and Payment Workflow — TV1, TV2 and TV3

**Status:** Backend/API paths source-reviewed; Customer UI handoff and live services are not E2E-tested.
**Last reviewed:** 2026-11-29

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

TV3 Customer Checkout calls Booking with a Customer JWT. Booking creation accepts exactly one of `slot_id` (legacy single-slot request) or `slot_ids` (multi-slot request); the server derives customer identity from the JWT and obtains authoritative time and price data from Court.

| Method and path | Request | Success response | Authorization/errors |
|---|---|---|---|
| POST /api/v1/bookings | `{"slot_id":123}` or `{"slot_ids":[123,124]}`; optional `Idempotency-Key` | 201 `BookingRead`, including `slots` for the complete selection | CUSTOMER JWT; 401/403; Court slot/session missing or conflict; 502 invalid Court response; 503 Court unavailable |
| POST /api/v1/bookings/{booking_id}/slots | Same exclusive `slot_id` or `slot_ids` body; `Idempotency-Key` required | 200 `BookingRead` | Adds slots to the active same-court, same-local-date session; overlapping selections are rejected; checkout/expiry prevents modification |
| POST /api/v1/bookings/{booking_id}/slots/{slot_id}/release | No body; `Idempotency-Key` required | 200 `BookingRead` | Releases only the selected slot while selection remains ACTIVE |
| POST /api/v1/bookings/{booking_id}/release | No body; `Idempotency-Key` required | 200 `BookingRead` | Releases the remaining active selection before checkout |
| POST /api/v1/bookings/{booking_id}/claim-checkout | No body; `Idempotency-Key` required | 200 `BookingRead` | Claims the exact selected slot set; selection becomes immutable and expiry is not extended |

Booking calls TV2 through these internal session APIs. All mutations require `X-Internal-Token` and `Idempotency-Key`; the GET requires `customer_id` as a query parameter and does not require an idempotency key. Court routes are not exposed through the public Gateway.

| Method and path | Request/authentication | Successful Court response fields | Error mapping |
|---|---|---|---|
| POST /internal/api/v1/hold-sessions | `{"customer_id":7,"slot_ids":[123,124]}`; shared internal token and idempotency key | `HoldSessionRead`: `hold_session_id`, `customer_id`, `status`, `created_at`, `expires_at`, `version`, `slots` | 404 missing slot; 409 unavailable, inactive, mixed court/date or conflict; upstream/internal-auth failure fails closed |
| POST /internal/api/v1/hold-sessions/{session_id}/slots | `{"customer_id":7,"slot_ids":[125]}`; same headers | Same `HoldSessionRead` schema | Adds to the existing session without extending expiry; only ACTIVE session accepts additions |
| GET /internal/api/v1/hold-sessions/{session_id}?customer_id=7 | Query `customer_id`; `X-Internal-Token` | Same `HoldSessionRead` schema | Reads session and may report/perform expiry transition |
| POST /internal/api/v1/hold-sessions/{session_id}/slots/{slot_id}/release | `{"customer_id":7}`; same mutation headers | Same `HoldSessionRead` schema | Releases one member slot; individual release is forbidden after checkout |
| POST /internal/api/v1/hold-sessions/{session_id}/release | `{"customer_id":7}`; same mutation headers | Same `HoldSessionRead` schema | Releases remaining held slots; Court supports release during CHECKOUT as well as ACTIVE |
| POST /internal/api/v1/hold-sessions/{session_id}/cancel-confirmed | `{"customer_id":7}`; same mutation headers | Same schema, status `RELEASED` and all membership states `RELEASED` | Requires CONFIRMED session and consistent membership data; historical RELEASED memberships are preserved while only confirmed slots owned by this session are released |
| POST /internal/api/v1/hold-sessions/{session_id}/claim | `{"customer_id":7,"expected_slot_ids":[123,124]}`; same mutation headers | Same schema, status `CHECKOUT` on success | Requires exact non-empty held set; does not extend expiry |
| POST /internal/api/v1/hold-sessions/{session_id}/confirm | `{"customer_id":7,"expected_slot_ids":[123,124]}`; same mutation headers | Same schema, status `CONFIRMED` on success | Requires CHECKOUT, exact set and unexpired session; state conflict/expired session returns 409 |

Each Court session slot snapshot contains `slot_id`, `court_id`, `venue_id`, `slot_date`, `start_time`, `end_time`, `price_per_hour`, `total_amount`, and `status`. The session response does not contain `court_name`, `venue_name`, `held_slot_ids`, or a session-level total. Booking validates and derives its held/active ID lists and total from the returned slot snapshots. `BookingRead` preserves top-level legacy `slot_id` and also returns `slots`, `hold_session_id`, and `hold_session_status`; clients must use `slots` to show a multi-slot booking. The local legacy `hold_id` is not a Court-issued ID.

On creation, Booking is `PENDING_PAYMENT`; all selected slots must be on one court and one HCMC local date, but need not be consecutive. Court calculates per-slot prices and total. The first successful HOLD establishes the ten-minute expiry; later additions do not reset it. Booking creation's `Idempotency-Key` remains optional in source, so clients should send one to replay an ambiguous create retry safely.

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

The checkout claim is performed by Booking's `POST /api/v1/bookings/{booking_id}/claim-checkout`; Payment's internal payment-context lookup also claims the exact Booking slot set before returning an eligible payment context. Claim changes the Court session to `CHECKOUT`, freezes its slot set, and does not extend expiry. Payment reads amount/customer/eligibility from Booking, not from the browser. On verified payment success, Payment persists `SUCCESS` and its notification outbox before calling Booking. Booking first saves `CONFIRMATION_PENDING`, then asks Court to confirm the entire expected slot set. Booking becomes `CONFIRMED` only after Court reports the session `CONFIRMED` with all expected slots. Failure leaves `CONFIRMATION_PENDING` for retry; an expired session cannot be revived by a late callback. Repeated callbacks do not create another Payment or Booking. Email is attempted only after Court confirmation; email delivery status is tracked separately from Payment's callback notification.

| Status | Meaning in this flow |
|---|---|
| PENDING_PAYMENT | Booking created and Court hold is active; eligible for payment until the hold expires |
| CONFIRMATION_PENDING | Payment succeeded; Booking is saved, but Court confirmation is not yet acknowledged |
| CONFIRMED | Court confirmation succeeded; eligible for QR issuance |
| CHECKED_IN | Owner successfully consumed the QR within the check-in window |
| COMPLETED | An Owner explicitly marks a CHECKED_IN booking complete; elapsed schedule time alone does not change status |
| CANCELLED | Active pre-checkout selection released, or eligible confirmed Booking cancellation completed. For multi-slot sessions Court releases confirmed slots atomically and preserves previously released memberships; legacy single-slot bookings retain the legacy slot-release path. |
| EXPIRED | Pending payment hold expired; release is attempted when the Booking service observes expiry |

Payment’s PaymentNotification status is distinct from Booking EmailLog delivery. SENT means Booking acknowledged processing the payment callback with status CONFIRMED or CHECKED_IN; email_status FAILED does not keep that callback notification pending. CONFIRMATION_PENDING, CANCELLED, EXPIRED, malformed responses and callback failures leave the Payment notification retryable as PENDING. This is a synchronous attempt plus an internal retry endpoint; no automatic retry worker is implemented. Booking email is attempted only after confirmation and does not roll back payment/booking when SMTP fails. A later repeated successful payment-result callback can retry a FAILED EmailLog, as covered by a mocked Booking test; because the Payment notification can already be SENT when email_status is FAILED, that email retry is not triggered by the normal Payment outbox retry path. No separate email retry endpoint/worker is implemented.

## 5. History, detail, cancellation, QR

| Method and path | Request/response | Rules |
|---|---|---|
| GET /api/v1/bookings/me | Query offset (default 0), limit (default 50, max 100) → BookingRead array | CUSTOMER JWT; only own bookings; reads may apply HOLD expiry transitions, but do not auto-complete bookings |
| GET /api/v1/bookings/{booking_id} | BookingRead | Customer sees own booking; Admin may view any; Owner access requires backend venue ownership verification. Missing is 404; unauthorized owner/resource is 403; ownership upstream failure fails closed |
| POST /api/v1/bookings/{booking_id}/cancel | No body → booking and refund_issued=false | Own CUSTOMER booking only; requires CONFIRMED, paid, not checked in, within 30 minutes after payment and before start. Multi-slot: Court `cancel-confirmed` must confirm the complete session release before Booking becomes CANCELLED. Legacy single-slot: Booking calls Court's legacy slot release. No automatic refund. |
| POST /api/v1/bookings/{booking_id}/qr | No body → booking_id, one-time qr_payload, issued_at | Own CUSTOMER booking only; status must be CONFIRMED. Stores SHA-256 hash, returns raw token once; unused token can be rotated; used token cannot be reissued |

Booking check-in requires a valid issued QR, a paid and confirmed booking, OWNER JWT, and Court-verified ownership for the submitted venue. The QR is single use. In normal mode, check-in is permitted from 30 minutes before the first reserved slot until strictly before that first slot ends, including for multi-slot bookings. The opt-in `BOOKING_DEMO_CHECKIN_MODE` environment flag bypasses only that time window and defaults to disabled; payment, booking state, QR validity, venue ownership, and one-time use remain enforced. There is no QR-specific expiry timestamp in the inspected model.

Booking Service scans every 60 seconds for paid `CONFIRMED`/`CHECKED_IN` bookings whose final reserved slot ended at least 15 minutes ago. It creates one durable `AWAITING_COMPLETION` in-app notification for the current Court-verified venue Owner; a unique booking/type key prevents duplicates. Owners can view payment and check-in status through `GET /api/v1/owner/overdue-bookings`, explicitly complete eligible checked-in bookings, or record an issue through `POST /api/v1/owner/bookings/{booking_id}/issues`. `NO_SHOW` is currently an issue type, not a Booking status. Notification delivery outside the Management UI (email/push) is not implemented.

### Confirmed Booking cancellation

1. The Customer calls `POST /api/v1/bookings/{booking_id}/cancel`. Booking derives customer identity from the JWT, checks that the Customer owns the Booking, and requires a paid `CONFIRMED` Booking that has not been checked in and is still within 30 minutes of payment and before the booking start.
2. For a multi-slot Booking, Booking calls Court `POST /internal/api/v1/hold-sessions/{session_id}/cancel-confirmed` with `X-Internal-Token`, a stable `Idempotency-Key` derived from the Booking code, and `{"customer_id":<customer_id>}`.
3. Court validates the CONFIRMED session and all memberships in one transaction. It accepts the historical `RELEASED` memberships created when the customer removed slots before checkout, leaves those memberships and their slots untouched, and releases only the remaining CONFIRMED slots owned by that session. The returned session and membership states are `RELEASED`.
4. Booking verifies Court returned the complete session with every membership released, then persists its session and slot states and changes the Booking to `CANCELLED`.
5. If Court commits cancellation but Booking persistence fails, Booking returns an error. A retry derives the same Court idempotency key and can replay Court's saved result to synchronize Booking. After the normal cancellation window, Booking permits only this reconciliation path when Court already reports the entire session released. There is no cross-service transaction or automatic recovery worker; retry is required.
6. The result contains `refund_issued: false`. Booking does not call Payment for a refund. The legacy single-slot path continues to release its Court slot through the legacy endpoint before marking the Booking cancelled.

Late Payment success callbacks cannot revive a cancelled Booking: Booking rejects success outside the eligible pending/confirmation states, and Court cannot confirm a released/cancelled session. A Payment already recorded as successful is not automatically refunded by cancellation.

The internal token is shared by the services and proves possession of that configured token; it does not uniquely identify which service is calling. The current implementation adds no separate service identity mechanism. Booking, Court, and Payment retain separate database ownership; cancellation is coordinated through APIs and does not access another service's database.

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
