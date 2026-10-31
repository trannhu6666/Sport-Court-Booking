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
| TV1 Auth | `frontend/management/assets/js/api.js`, Auth integration configuration | Sign-in and `/api/v1/users/me` are provisional until TV1 confirms the endpoint, JWT format and session handoff. Do not add a demo login or client-side role override. |
| TV2 Court | `frontend/management/assets/js/app.js`, `frontend/management/assets/js/api.js` | Original venue, court and schedule UI remains present. Requests target the provisional Court base URL on port 8003 and show service errors when unavailable. Confirm routes and ownership behavior with TV2 before enabling writes. |
| TV3 Booking/Payment | `frontend/management/assets/js/owner-bookings-api.js`, `owner-checkin-api.js`, `admin-api.js`, and `app.js` | Owner booking/revenue and Admin booking/check-in audit use the routes in API Contract v2. Booking service enforces JWT role and ownership. |
| Customer | `frontend/customer*.html`, `frontend/customer/`, `frontend/assets/js/tv3-*`, `frontend/assets/css/` | Separate responsive customer website. Court discovery remains empty until a real Court API is available; customer forms do not request slot or hold IDs. |

Keep new reusable Owner/Admin pages inside the existing SPA unless a route must be independently addressable. Keep Customer layout and navigation separate. Do not copy reference-project demo records or write operations.

## API routing

`frontend/management/assets/js/config.js` contains local development defaults only:

- Auth: `http://localhost:8000`
- Booking: `http://localhost:8001`
- Payment: `http://localhost:8002`
- Court (provisional TV2): `http://localhost:8003`

The management request adapter routes Auth, Court and TV3 paths to their service. The frontend still needs the confirmed TV1 authentication/session contract and allowed CORS or an approved gateway before cross-service browser requests can be considered integrated. These defaults are not production configuration.

Implemented TV3 page requests:

- Owner bookings: `GET /api/v1/owner/bookings`.
- Owner booking detail: `GET /api/v1/bookings/{id}`; remains fail-closed if the backend has no Owner ownership adapter.
- Owner check-in: `POST /api/v1/owner/check-ins`; the Owner supplies the managed venue ID and the service verifies ownership. The UI never treats a local state change as check-in success.
- Owner revenue: `GET /api/v1/owner/revenue`; the server verifies venue ownership and returns confirmed revenue. Missing ownership configuration returns an unavailable state.
- Admin bookings: `GET /api/v1/admin/bookings` and detail `GET /api/v1/bookings/{id}`.
- Admin check-in audit: `GET /api/v1/admin/check-ins` with result, date and pagination filters. QR token/hash fields are not rendered.

TV1 Users and TV2 catalogue/schedule screens preserve their original structure but remain dependent on those services. Current TV3 API Contract v2 does not expose Admin payments or Owner payment lookup, so these were not added to the management screens.

## Local preview

From the repository root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://localhost:5500/owner.html`, `admin.html`, or `customer.html`. The Owner/Admin entries load `management/index.html`; sign-in is required before role routes render. Bootstrap 5.3.3, Bootstrap Icons 1.11.3 and html5-qrcode 2.3.8 use local assets. Camera access requires browser permission and HTTPS or localhost.
