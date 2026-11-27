# TV3 frontend

Static HTML, CSS and vanilla JavaScript for the Customer website and the reused Owner/Admin Management Web. Customer remains a separate responsive booking experience. Owner and Admin use the original management renderer and stylesheet in `management/`; its demo data and demo modules are excluded.

## Entry points

| Role | Entry | Main pages |
|---|---|---|
| Customer | `customer.html` | Home |
| Customer | `customer/find-courts.html`, `customer/court-detail.html` | Court search and venue detail (TV2 integration pending) |
| Customer | `customer/booking-payment.html` | Booking creation and payment (TV3) |
| Customer | `customer/my-bookings.html`, `customer/booking-detail.html`, `customer/booking-qr.html`, `customer/checkin-success.html` | Booking history, cancellation, QR ticket and check-in result (TV3) |
| Customer | `customer/account.html`, `customer/sign-in.html` | Account and sign-in screens (TV1-owned; sign-in page is supplied by the TV1 branch) |
| Owner | `owner.html` | Management SPA: dashboard, venues/courts, schedule, bookings, QR check-in, revenue and settings |
| Admin | `admin.html` | Management SPA: dashboard, users, venue registry, schedule, bookings, check-in audit and settings |

Owner/Admin menu items use the original Management Web hash-navigation, so pages switch inside one application. The source at `docs/ui-reference/management-web/` is read-only. SOA-specific API adapters live in `frontend/management/assets/js/`.

## Run locally

From the repository root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://localhost:5500/customer.html`, `customer/find-courts.html`, `customer/my-bookings.html`, `customer/account.html`, `owner.html`, or `admin.html`. Management requires an actual Auth Service sign-in and role claim; no preview identity is included.

The command above serves static pages only. API-enabled pages use same-origin `/api/v1/...` paths and must be served by the Nginx Gateway to reach backend services; the standalone Python server does not proxy API requests.

## Customer page handoff contracts

- Shared navigation is rendered by `assets/js/tv3-navigation.js`; page paths are ordinary static HTML routes and remain usable without a build step.
- TV2 owns Court Search, Court Detail, and time slot selection. After receiving a real selected slot from Court Service, TV2 calls `window.TV3Navigation.startBookingForSlot(slot.id)`. The helper validates a positive numeric slot ID and stores it in tab-scoped `sessionStorage` under `tv3.selectedSlotId`, then navigates to Booking/Payment. It does not call an invented Court API or create sample bookings.
- Booking/Payment reads the selected slot from that handoff and sends only `{slot_id}` to `POST /api/v1/bookings`. The Booking Service owns hold, price calculation, and the `PENDING_PAYMENT` state. After successful creation, the slot handoff is cleared; only the non-secret `booking_id` is retained in the checkout URL for reload and payment return.
- Payment initiation and attempt IDs/keys, JWTs, and payment credentials are not added to the URL. Existing booking detail and QR links use the non-secret booking identifier needed to load the protected API resource.
- TV1 owns authentication and profile pages and the adapter file `assets/js/tv1-auth.js`. The shared JavaScript interface is `window.AUTH.getAccessToken()`; this is an adapter interface, not an Auth Service REST endpoint. The adapter stores the agreed `access_token`, `user_role`, and `user_info` keys in `localStorage`; TV3 never reads those keys directly or puts a token in a URL.
- The adapter retains `window.TV1_AUTH` only as a temporary compatibility alias for existing TV1 account/welcome consumers; new code uses `window.AUTH`.
- Customer My Bookings, Booking Detail, Booking Payment, Booking QR, and Check-in Confirmation load scripts in this order: `tv3-navigation.js`, `tv1-auth.js`, `tv3-api.js`, `tv3-customer.js` (with page-specific vendor scripts loaded separately). Protected API calls must be same-origin relative `/api/v1/...` requests served through Nginx Gateway. TV3 sends the adapter token as `Authorization: Bearer <token>`.
- A missing or expired token blocks the request and provides a sign-in link. HTTP 401 clears the current session when the adapter supports `clearSession()` and provides a sign-in path back to the approved Customer booking page. HTTP 403 remains a permission error and does not clear the session. Auth login accepts only the approved Customer booking routes as `next` destinations; query parameters are allowlisted and no token is included.
- TV3 owns Booking, Payment, booking history, cancellation, payment status, and QR. API state is always read from Booking/Payment services. The lifecycle shown by the UI follows `PENDING_PAYMENT` → `CONFIRMATION_PENDING` → `CONFIRMED`; a payment result or browser return alone is not rendered as confirmed.

### File ownership for parallel work

| Member | Ownership | Integration boundary |
|---|---|---|
| TV1 (Vy) | `customer/sign-in.html`, `customer/account.html` and TV1-owned auth/profile screens/scripts | Provide `assets/js/tv1-auth.js` with the primary `window.AUTH.getAccessToken()` interface, shared session keys, and sign-in/profile behavior. |
| TV2 (Như) | `customer/find-courts.html`, `customer/court-detail.html` and Court search/detail/slot scripts | Consume real Court API results and call `TV3Navigation.startBookingForSlot(slot.id)` after a user selects an available slot. |
| TV3 (Trân) | `customer/booking-payment.html`, `customer/my-bookings.html`, `customer/booking-detail.html`, `customer/booking-qr.html`, `customer/checkin-success.html`, `assets/js/tv3-customer.js` | Use the Booking/Payment contracts documented in `docs/api-endpoints.md`; do not fabricate auth, court, booking, or payment success. |

## Service routing and current limits

All frontend API clients use relative `/api/v1/...` paths through the current origin. The Nginx Gateway routes Auth (`auth`, `users`, `admin/users`, `admin/owners`), Court (sports, venues, courts, reviews and their configured owner/admin routes), Booking (bookings, owner bookings/check-ins/revenue and admin bookings/check-ins), and Payment (payments and admin payments). The gateway preserves the `/api/v1/...` prefix.

The current Nginx routing has no upstream location for `/api/v1/time-slots` or `/api/v1/admin/catalogue/summary`, although the Management UI requests both. Those calls remain unavailable through the Gateway until TV2 confirms and adds the agreed routes; this frontend does not substitute another endpoint. Live Gateway behavior has not been verified here.

TV3 owner booking, check-in, revenue and Admin booking/audit pages render real API responses and show empty/error states when unavailable. Venue ownership is always checked server-side. Do not paste tokens into the page or treat a VNPay Return URL as payment confirmation. The customer booking form only accepts `slot_id` through the documented slot handoff; a real Court selection flow is still needed before booking creation can start.

Bootstrap 5.3.3, Bootstrap Icons 1.11.3, QRCode.js 1.0.0 and html5-qrcode 2.3.8 are local under `assets/vendor/`, with their licenses. The browser UI has no build step.

The Auth adapter interface standardization does not change any Auth, Booking, or Payment REST route, method, request, response, JWT claim, or storage key. **API Contract unchanged.**
