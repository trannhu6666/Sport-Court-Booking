# Frontend UI and integration guide

## Reused Management Web

Owner and Admin use the original `management-web` single-page renderer and stylesheet copied from the read-only reference at `docs/ui-reference/management-web/`:

- `frontend/management/assets/js/app.js` — original page renderer, hash navigation, tables, filters, modals, responsive drawer and scanner lifecycle. SOA-specific changes are limited to disabling demo entry, adapting Booking/Payment API routes and rendering fields returned by TV3.
- `frontend/management/assets/css/management.css` — the original Management Web stylesheet, retained as-is.
- `frontend/management/index.html` — local Bootstrap, Bootstrap Icons, management assets and script loading order.
- `frontend/owner.html` and `frontend/admin.html` — entry points to the shared authenticated management SPA.

The UI's role-based page routes are internal hash routes, so each menu item resolves to a real screen in the same app. The original demo datasets and demo modules are not loaded. No mock identity, CRUD persistence, or success result is available in the SOA UI.

## Ownership for team work

| Area | Primary files | Integration boundary |
|---|---|---|
| TV1 Auth | `frontend/management/assets/js/api.js`, Auth integration configuration | Management calls Auth routes through the same-origin Gateway. Its token remains in `sessionStorage["managementAccessToken"]`, separate from the Customer adapter's localStorage session; coordinate before unifying session behavior. Do not add a demo login or client-side role override. |
| TV2 Court | `frontend/management/assets/js/app.js`, `frontend/management/assets/js/api.js` | Management requests use `/api/v1/...` paths through the Gateway. TV2's current Compose maps Court to `court-service:8002`; confirm route behavior against TV2 source before enabling writes. |
| TV3 Booking/Payment | `frontend/management/assets/js/owner-bookings-api.js`, `owner-checkin-api.js`, `admin-api.js`, and `app.js` | Owner booking/revenue and Admin booking/check-in audit use the routes in API Contract v2. Booking derives Owner identity from the authenticated principal and verifies venue ownership through Court. |
| Customer | `frontend/customer*.html`, `frontend/customer/`, `frontend/assets/js/tv3-*`, `frontend/assets/css/` | Separate responsive customer website. TV2 owns discovery and slot selection; TV3 Checkout consumes the selected slot ID. The inspected TV2 branch has API routes but no completed discovery-to-TV3 browser handoff; see the [TV2–TV3 handoff guide](integration/customer-court-selection-tv2-tv3.md). |

Keep new reusable Owner/Admin pages inside the existing SPA unless a route must be independently addressable. Keep Customer layout and navigation separate. Do not copy reference-project demo records or write operations.

## API routing

`frontend/management/assets/js/config.js` sets `gatewayBasePath` to an empty same-origin prefix by default. `frontend/management/assets/js/api.js` and its feature clients call relative `/api/v1/...` paths; with the TV2 Gateway serving the frontend, the browser uses Nginx on port 8080. Compose upstreams are Auth `auth-service:8001`, Court `court-service:8002`, Booking `booking-service:8003`, and Payment `payment-service:8004`. The management session storage remains distinct from the Customer adapter, so shared sign-in behavior still needs coordination. Source inspection does not establish a browser or live Gateway test.

The current Management Court screens still call `GET /api/v1/courts?venue_id=...` and `GET /api/v1/time-slots?court_id=...` from `frontend/management/assets/js/app.js`. The inspected TV2 public Court router instead provides venue courts at `/api/v1/venues/{venue_id}/courts` and slots at `/api/v1/courts/{court_id}/slots?date=...`; the inspected Nginx Court location does not include `time-slots`. These Management requests therefore do not map to the inspected Court routes/Gateway location. TV2 and the owner of the Management screen should coordinate the route mapping before claiming those Court pages are integrated.

Implemented TV3 page requests:

- Owner bookings: `GET /api/v1/owner/bookings`.
- Owner booking detail: `GET /api/v1/bookings/{id}`; the backend verifies the Owner's venue through Court and fails closed if verification is unavailable.
- Owner check-in: `POST /api/v1/owner/check-ins`; the Owner supplies the managed venue ID and the service verifies ownership. The UI never treats a local state change as check-in success.
- Owner bookings: the server discovers candidate venue IDs from Booking rows, verifies each distinct venue with Court, then paginates only positively verified bookings. A Court verification error other than venue-not-found fails the request safely.
- Owner revenue: `GET /api/v1/owner/revenue`; the server verifies venue ownership and returns confirmed revenue. Missing ownership configuration or an unavailable verification service returns an error state.
- Admin bookings: `GET /api/v1/admin/bookings` and detail `GET /api/v1/bookings/{id}`.
- Admin check-in audit: `GET /api/v1/admin/check-ins` with result, date and pagination filters. QR token/hash fields are not rendered.

TV1 Users and TV2 catalogue/schedule screens preserve their original structure but remain dependent on those services. Current TV3 API Contract v2 does not expose Admin payments or Owner payment lookup, so these were not added to the management screens.

## Local preview

From the repository root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://localhost:5500/owner.html`, `admin.html`, or `customer.html`. The Owner/Admin entries load `management/index.html`; sign-in is required before role routes render. Bootstrap 5.3.3, Bootstrap Icons 1.11.3 and html5-qrcode 2.3.8 use local assets. Camera access requires browser permission and HTTPS or localhost.
