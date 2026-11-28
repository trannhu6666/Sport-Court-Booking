# TV2–TV3 Customer Court Selection Integration Guide

This guide explains how TV2's Court discovery and slot-selection screens hand a real Court slot to TV3's existing Booking Checkout. It documents the code and contracts inspected on `feature/tv2-backend` and `feature/tv3-backend`; it does not claim a browser or live integration test has passed.

## 1. Purpose and ownership boundary

- **TV2 (Như)** owns Court Service, Nginx Gateway, Customer Home, court search, court detail, and time-slot selection.
- **TV3 (Trân)** owns Booking and Payment Services, QR, and Customer Booking, Checkout, History, and QR pages.
- TV2 should implement discovery and selection using the real Court APIs, then pass only the selected slot ID to TV3. TV2 should not recreate the Booking API or checkout UI.
- TV3's Booking Service is authoritative for the final hold, booking time, and amount. A displayed AVAILABLE slot can be taken by another customer before checkout.

Ghi chú: TV2 chọn slot; TV3 xác nhận giữ chỗ và tạo booking.

## 2. Current implementation status

### Integration branch update

The `integration` working tree contains a TV2-owned discovery implementation in `frontend/assets/js/tv2-court-discovery.js`, loaded by the customer home, court search, and court detail pages. It uses public Court endpoints through relative `/api/v1/...` paths and renders API responses. A local Chromium check through the Gateway rendered home, search, and venue details without console or failed-network errors on 2026-11-29. No AVAILABLE slot was returned for the next eight days, so slot selection and the browser handoff were not exercised.

The Management Court UI uses role-specific Owner/Admin routes. Owner data comes from `/api/v1/owner/venues`; Admin data comes from `/api/v1/admin/venues` and `/api/v1/admin/sports`. Schedules load by date from `/api/v1/courts/{court_id}/slots?date=...`. The UI does not call delete endpoints or a catalogue-summary endpoint because Court Service does not provide those routes.

### Verified by source inspection

- TV2's public API routes and Gateway paths are present in the current TV2 branch.
- TV3 exposes `window.TV3Navigation.startBookingForSlot(slotId)` from `frontend/assets/js/tv3-navigation.js`.
- TV3 Checkout reads the selected slot ID and calls `POST /api/v1/bookings` with `{"slot_id": <id>}`.
- Booking Service calls Court's internal hold endpoint and uses the returned Court data to create the booking.

### Source branch findings and remaining verification

- The TV2 source branch inspected did not contain the Customer discovery page or an invocation of the TV3 bridge; its `frontend/customer/init.js` was empty. The integration-branch implementation described above fills that handoff in this working tree.
- The 2026-11-29 browser check covered live Home/Search/Detail pages through the Gateway, but did not reach a selectable slot. Task 4 separately exercised Booking–Court hold/confirm/release and mock Payment using the local running services. The combined browser-to-booking flow remains unverified.

## 3. Court API reference

Use relative paths through the Gateway on the same origin, normally `http://localhost:8080`. Do not call service container ports from browser code.

| Method and path | Query | Response/use |
|---|---|---|
| `GET /api/v1/sports` | None | Active sports, each with `id`, `name`, `status`, and `created_at`. |
| `GET /api/v1/venues` | Optional `keyword`, `location`, `sport_id` | Active venues with court data. Search returns active courts; `sport_id` filters venues to those with an active court in that sport. No pagination is implemented. |
| `GET /api/v1/venues/{venue_id}/courts` | None | Venue details and its courts. The response can include non-active courts, so check each court's `status` before offering it. A missing/inactive venue returns 404. |
| `GET /api/v1/courts/{court_id}/slots?date=YYYY-MM-DD` | Required `date` | Slots ordered by start time. Slot fields include `id`, `court_id`, `slot_date`, `start_time`, `end_time`, `status`, `hold_expires_at`, and `version`. |

The court data includes `id`, `venue_id`, `sport_category_id`, `sport_name`, `name`, `price_per_hour`, `status`, and `media`. A slot response does **not** contain the final booking amount. Only offer slots whose status is `AVAILABLE`; do not treat `HOLD` or `CONFIRMED` as selectable. The slot listing can release an expired HOLD while serving the request, so availability may change between viewing and selection.

These public Court routes do not require a JWT in the inspected TV2 source. The Gateway preserves the `/api/v1/...` prefix and routes Court paths to `court-service:8002`. Internal paths are blocked at the Gateway and must not be called by browser code.

## 4. TV3 bridge integration

Load TV3's navigation script before the TV2 page's own JavaScript. For a page under `/customer/`, the relative script path is:

```html
<script src="../assets/js/tv3-navigation.js"></script>
<script src="path/to/tv2-court-page.js"></script>
```

The verified export is `window.TV3Navigation.startBookingForSlot(slotId)`. It validates a positive numeric ID, stores it in `sessionStorage`, then navigates to TV3's `customer/booking-payment.html`. If the bridge is missing, show an unavailable message; do not report a booking as created.

Example for a TV2 slot selection handler (adapt event binding to TV2's existing UI):

```javascript
function onSelectSlot(slot) {
  if (slot.status !== "AVAILABLE") {
    showMessage("This time is no longer available. Please choose another slot.");
    return;
  }

  const startBooking = window.TV3Navigation?.startBookingForSlot;
  if (typeof startBooking !== "function") {
    showMessage("Booking checkout is temporarily unavailable.");
    return;
  }

  startBooking(slot.id);
}
```

Do not assume the bridge exists unless the script has loaded. No court name, venue name, date, time, or price needs to be sent to Checkout; TV3 obtains the authoritative booking values from Court during the hold.

## 5. What happens in Booking Checkout

1. The bridge opens the TV3 checkout page with the selected slot ID available in session storage. The page also supports a numeric `slot_id` query parameter as an alternate handoff.
2. Checkout asks the user to create the booking. It calls `POST /api/v1/bookings` through the Gateway with a Customer Bearer token and JSON body `{"slot_id": <real_slot_id>}`.
3. Booking Service derives the customer ID from the verified JWT. It calls Court internally to hold the slot for 10 minutes and uses Court's response for the slot, court, venue, start/end times, and amount.
4. On success, Booking Service returns HTTP 201 with an initial `PENDING_PAYMENT` booking. Checkout displays the server-returned time/amount and then allows payment actions.
5. Payment success alone does not mean the booking is confirmed. Checkout shows `CONFIRMATION_PENDING` separately while Court confirmation is unresolved.

Authentication is required to create the booking. TV3 Checkout loads `tv1-auth.js` before `tv3-api.js`; the API client sends `Authorization: Bearer <token>`. If the user is not signed in or the token is rejected, the user must sign in before retrying. Discovery itself can remain public.

## 6. Browser testing guide

Run the agreed Compose stack only in a test environment with disposable data and the group's configured environment. Do not use a shared or production database for this test.

1. Open the site through the Gateway, for example `http://localhost:8080`.
2. In DevTools Network, verify sports/search/detail/slot requests use relative `/api/v1/...` routes and return Court data. Confirm the slot request includes `?date=YYYY-MM-DD`.
3. Choose a slot whose returned status is `AVAILABLE`. Verify the TV3 bridge script loaded and the browser navigates to `customer/booking-payment.html`.
4. Sign in as a test Customer if prompted. Click **Create booking** and inspect the Network request: `POST /api/v1/bookings`, Bearer Authorization, and body containing only the real `slot_id`.
5. Verify a successful response is HTTP 201, status `PENDING_PAYMENT`, and Checkout displays the returned amount and booking time. Confirm later payment/confirmation states come from service responses.
6. Repeat with a slot that another test request has already held. Checkout should show an error and must not show a successful booking.

Screenshots and sanitized Network request/response evidence should omit JWTs, internal tokens, and personal data.

## 7. Test cases and expected results

| Case | Expected result |
|---|---|
| Search with no filters | Active venues/courts are rendered from the API; empty response has an honest empty state. |
| Search with `keyword`, `location`, or `sport_id` | Query parameters reach Court unchanged and matching results are rendered. |
| Venue detail for missing/inactive venue | UI shows not-found state; no fabricated details. |
| Slot request without valid date | Validation error is shown; no fake availability. |
| Slot list includes AVAILABLE and held/confirmed slots | Only AVAILABLE slots can be selected. |
| Selected slot is handed off | `startBookingForSlot(slot.id)` opens Checkout with that slot ID. |
| Booking create succeeds | 201 response and `PENDING_PAYMENT`; displayed price/time come from server response. |
| Slot is missing or unavailable at hold time | Show retry/reselect message; no success state. Expected Booking errors include 404 for missing slot and 409 for conflict/unavailable. |
| Customer token is missing/invalid | Require sign-in; do not claim booking success. |
| Court service is unavailable or internal integration fails | Show a retryable error; no successful booking is shown. |
| Payment succeeds but Court confirmation is pending | Show `CONFIRMATION_PENDING`, not `CONFIRMED`. |

## 8. TV2 completion checklist

- [x] Add integration-branch home, search, venue/court detail, and time-selection screens using the Court routes.
- [x] Call public Court APIs through relative Gateway paths and render API responses.
- [x] Add loading, empty, validation, not-found, and upstream-error handling.
- [x] Offer only active courts and slots whose API status is `AVAILABLE`.
- [x] Load `../assets/js/tv3-navigation.js` before the Court discovery script.
- [x] Call `TV3Navigation.startBookingForSlot(slot.id)` with the real numeric slot ID.
- [x] Open Home, Search, and Court Detail in Chromium through the Gateway; live venue/court data rendered with no console or failed-request errors.
- [ ] Verify selecting an API-returned AVAILABLE slot and handing its real ID to TV3 Checkout; no available slot was returned in the eight-day browser check.

The checked items describe implemented source behavior only. They do not imply browser or E2E completion.

## 9. TV3 completion checklist

- [x] Provide the `TV3Navigation.startBookingForSlot(slotId)` handoff.
- [x] Read the selected slot ID in TV3 Checkout and submit only `slot_id` to Booking Service.
- [x] Use the Customer JWT for the protected Booking API request.
- [x] Obtain booking time and amount from the server rather than the browser.
- [ ] Verify the combined flow with TV2 in a browser and through the live Gateway/services.

## 10. Known limitations and coordination points

- The inspected TV2 source branch still has Court APIs and Gateway routing but no populated Customer discovery page or bridge call. The integration working tree has a local discovery implementation; its live Home/Search/Detail rendering is browser-checked, while slot selection and TV3 handoff still need a date with an AVAILABLE slot.
- The venue search API has no pagination. Venue detail can include non-active courts; the UI must filter by status.
- Availability can change after it is displayed. Court's hold response is the final authority; a conflict requires the Customer to select another slot.
- `docs/api-endpoints.md` has been reconciled with current TV2 Compose, Gateway, Court source, and TV3 source. Recheck both documents against the exact revisions being integrated; neither static review nor mocked tests establish live connectivity.
- Static inspection and local live Gateway/API tests are complete for the recorded cases. The real browser slot-to-booking handoff, a fresh deployment, VNPay Sandbox, and full customer E2E remain pending.
- Confirm with TV2 that their page loads the bridge at the documented path and calls the exact `TV3Navigation.startBookingForSlot(slot.id)` export. Confirm how the team will capture sanitized integration evidence.
