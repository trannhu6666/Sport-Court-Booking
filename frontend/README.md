# Customer and Management frontend

The frontend is static HTML, CSS, and vanilla JavaScript. It has no build step. Customer pages provide court discovery and booking flows; Owner/Admin pages reuse the Management Web application with role-specific navigation and API adapters.

## Entry points

| Role | Entry | Main pages |
|---|---|---|
| Customer | \`customer.html\` | Home and featured active venues |
| Customer | \`customer/find-courts.html\` | Search venues by keyword and sport |
| Customer | \`customer/court-detail.html?venue_id={id}\` | Venue details, active courts, availability, reviews, and multi-slot selection |
| Customer | \`customer/booking-payment.html\` | Existing booking checkout and payment |
| Customer | \`customer/my-bookings.html\`, \`customer/booking-detail.html\`, \`customer/booking-qr.html\`, \`customer/checkin-success.html\` | Booking history, details, cancellation, QR ticket, and check-in result |
| Customer | \`customer/account.html\`, \`customer/sign-in.html\` | Profile and sign-in |
| Owner | \`owner.html\` | Management application with Owner navigation |
| Admin | \`admin.html\` | Management application with Admin navigation |

The Management UI uses hash navigation inside one application. \`management/preview.html\` is a separate sample-data preview; it is not the production application and does not authenticate users or call mutation APIs. See [Management UI Preview](management/PREVIEW.md).

## Run locally

For the complete application, start the Docker Compose stack from the repository root and open the Gateway:

- Customer: \`http://localhost:8080/customer.html\`
- Owner/Admin: \`http://localhost:8080/management/index.html\`

The Gateway serves the static frontend and proxies same-origin \`/api/v1/...\` requests to the backend services. The Management UI requires a real Auth Service session and the corresponding role.

For visual inspection of static pages only, run from the repository root:

\`\`\`sh
python -m http.server 5500 --directory frontend
\`\`\`

Then open \`http://localhost:5500/customer.html\` or another frontend page. This static server does not proxy API requests, so API-backed pages will not work end-to-end through it.

## Customer Court discovery and booking flow

The current TV2 Court discovery implementation is integrated through \`assets/js/tv2-court-discovery.js\` and is loaded by the Customer home, court search, and court detail pages.

| User action | API request |
|---|---|
| Load active sports for the filter | \`GET /api/v1/sports\` |
| Search venues by keyword and/or sport | \`GET /api/v1/venues?keyword=...&sport_id=...\` |
| Load a venue and its courts | \`GET /api/v1/venues/{venue_id}/courts\` |
| Load a court's availability for a date | \`GET /api/v1/courts/{court_id}/slots?date=YYYY-MM-DD\` |
| Load paginated court reviews | \`GET /api/v1/courts/{court_id}/reviews?limit=...&offset=...\` |

The discovery UI displays active venues and courts, and allows selection only of future slots returned with status \`AVAILABLE\`. The current UI permits up to five slots for one court on one date. Displayed price totals are estimates; Booking/Court services remain authoritative for availability and price snapshots.

When the Customer continues, the page requires an authenticated session. Anonymous users are redirected to sign-in and returned to the selected venue page. The current TV2 flow creates the booking directly; it does **not** rely on the older single-\`slot_id\` browser handoff:

\`\`\`http
POST /api/v1/bookings
Authorization: Bearer <access-token>
Idempotency-Key: <generated-key>
Content-Type: application/json

{"slot_ids":[101,102]}
\`\`\`

Booking Service coordinates a Court HOLD session and returns the booking with its held slot snapshots. The frontend proceeds only when the response identifies a \`PENDING_PAYMENT\` booking, an \`ACTIVE\` HOLD session, and every selected slot as \`HELD\`. It then opens Booking/Payment checkout using the non-secret \`booking_id\`. The backend, not the browser, controls the actual HOLD expiry, price, and booking/payment state.

## Authentication and shared frontend contracts

- TV1 owns Auth/User behavior and the adapter \`assets/js/tv1-auth.js\`.
- The shared browser interface is \`window.AUTH.getAccessToken()\`; it is a JavaScript adapter, not an Auth Service REST endpoint.
- The adapter owns the agreed session storage keys and exposes session helpers. Other frontend modules should use the adapter rather than reading token storage directly.
- Protected same-origin API requests send \`Authorization: Bearer <token>\`. Tokens and payment credentials must not be placed in URLs.
- A successful browser redirect from a payment provider is not, by itself, proof of payment. Payment state comes from the Payment Service's verified result and Booking's resulting state.
- \`assets/js/tv3-navigation.js\` retains slot-selection navigation helpers for compatible flows. The current TV2 Court discovery flow instead posts the selected \`slot_ids\` to Booking and opens checkout with the returned booking ID.

## Gateway routing and known limitations

The current Nginx Gateway routes the Auth, Court, Booking, and Payment prefixes configured in \`gateway/nginx.conf\`. Court discovery routes used above are included. Internal service routes are blocked from browser access.

Two Management UI requests are not currently routed by the Gateway:

- \`/api/v1/time-slots\`
- \`/api/v1/admin/catalogue/summary\`

Do not treat those Management features as fully API-backed through the Gateway until the corresponding routes are implemented and verified. Other Management pages should be judged by their actual configured API routes and their runtime responses; the presence of a screen alone does not prove that its workflow is operational.

For interactive API schemas, use the FastAPI Swagger UI for each service while the stack is running:

- Auth: \`http://localhost:8001/docs\`
- Court: \`http://localhost:8002/docs\`
- Booking: \`http://localhost:8003/docs\`
- Payment: \`http://localhost:8004/docs\`

See the repository root [README](../README.md) for setup, environment configuration, ports, and test commands.
