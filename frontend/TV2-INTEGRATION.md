# TV2 Frontend Integration Contract

## Ownership
Plain HTML/CSS/JavaScript + Bootstrap 5.3.3. TV2 screens only:
- Customer: Home, Search Court List, Court Detail, Court Time/Slot Selection.
- Owner: Court Dashboard, Venue Management, Court Management, Schedule Management.
- Admin: Venue Management, Court Management.
TV1 owns authentication/profile and user/owner management. TV3 owns booking/payment/history/QR/check-in/revenue. Do not implement or duplicate their screens here.

## Folder structure
- `index.html`: Customer landing.
- `customer/`: search and court detail/slot selection.
- `owner/`: dashboard, venue, court, schedule.
- `admin/`: venue and court management.
- `assets/css/theme.css`: shared design tokens and responsive layouts.
- `assets/js/api.js`: relative Gateway API client; reads shared `access_token`, `user_role`, `user_info`.
- `assets/js/layout.js`: shared navigation shell.
- Role scripts: `customer.js`, `owner.js`, `admin.js`.

## API contracts verified against TV2 Court Service
Public:
- `GET /api/v1/sports`
- `GET /api/v1/venues?keyword=&location=&sport_id=`
- `GET /api/v1/venues/{venue_id}/courts`
- `GET /api/v1/courts/{court_id}/slots?date=YYYY-MM-DD`
Owner:
- `GET/POST /api/v1/owner/venues`
- `PUT /api/v1/owner/venues/{venue_id}`
- `POST /api/v1/owner/venues/{venue_id}/courts`
- `PUT /api/v1/owner/courts/{court_id}`
- `POST /api/v1/owner/courts/{court_id}/slots`
Admin:
- `GET /api/v1/admin/venues`
- `PATCH /api/v1/admin/venues/{venue_id}/status`
- `PATCH /api/v1/admin/courts/{court_id}/status`

All browser requests use relative `/api/v1/...` paths through Nginx. Protected requests send `Authorization: Bearer <access_token>`. TV1 must coordinate and confirm the token keys before merging the login page. No mock records or mock successful API responses are used.

## TV2 -> TV3 handoff
When the customer selects an AVAILABLE slot, call `window.TV3Navigation.startBookingForSlot(slotId)`. TV2 does not create bookings, calculate authoritative totals, process payment, or own QR flows. If TV3's module is not loaded, the UI emits `tv2:slot-selected` and explains that booking handoff is awaiting integration; this is not a booking.

## Gateway / Compose
Current `docker-compose.yml` already mounts `./frontend:/usr/share/nginx/html:ro`. Existing `gateway/nginx.conf` has the Court Service route prefixes needed by these pages. Keep shared routing and Compose edits coordinated with TV1/TV3.
