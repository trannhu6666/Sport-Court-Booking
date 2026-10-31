# TV3 frontend

Static HTML/CSS/ES6 pages for Customer, Owner and Admin. The screens use Bootstrap 5 and share `assets/tv3.css` and the `assets/js/tv3-*` modules. The wireframes in `FinalProject_BasicUI.pdf` were used as flow references; Customer screens are responsive web pages.

## Pages

| Role | Page |
|---|---|
| Customer | `customer.html` booking history |
| Customer | `customer/booking-payment.html?slot_id=...` / `?booking_id=...` |
| Customer | `customer/booking-detail.html?id=...` |
| Customer | `customer/booking-qr.html?id=...` |
| Customer | `customer/checkin-success.html?id=...` |
| Owner | `owner.html` bookings (currently blocked by ownership contract) |
| Owner | `owner/booking-detail.html?id=...` |
| Owner | `owner/qr-checkin.html` |
| Admin | `admin.html` booking management |
| Admin | `admin/booking-detail.html?id=...` |
| Admin | `admin/checkins.html` |

## Local serving and service configuration

Serve the static files from the repository root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://localhost:5500/customer.html`, `owner.html`, or `admin.html`. API base URLs default to Booking `http://localhost:8001` and Payment `http://localhost:8002`. A host page may set `window.TV3_CONFIG = { bookingBaseUrl: "...", paymentBaseUrl: "..." }` before loading `assets/js/tv3-api.js`.

The repository has no TV1 Auth frontend/token adapter and no shared gateway/CORS configuration. Before real browser API calls can work, the host application must provide `window.TV1_AUTH.getAccessToken()` backed by its existing authenticated session and route requests through an approved same-origin gateway or allow the frontend origin in service CORS policy. Do not paste a token into the page or add browser persistence. TV3 does not invent a JWT storage policy or fake identity.

## API-backed behavior and known backend limits

- Customer history/detail/cancel and QR screens use Booking endpoints from [API Contract v2](../docs/api-endpoints.md). Payment initiation, status, MOCK attempts and VNPay URL use Payment APIs. Amount is always rendered from backend data.
- To begin from TV2, pass its selected `slot_id` to `booking-payment.html`; Booking then asks Court to create the hold. Court/Auth are not integrated in this repository, so creation remains unavailable until those contracts and service configuration are supplied.
- QR contents are generated only from a successful QR issuance response and remain in page memory. The app does not store QR tokens in local/session storage or log them. Webcam scanning uses `html5-qrcode`; camera access requires HTTPS or localhost.
- Owner booking list is intentionally shown as BLOCKED while the Booking API fails closed pending TV2 venue-ownership verification. Owner detail may have the same restriction. Owner check-in calls the protected endpoint and does not bypass ownership checks.
- Owner revenue uses `GET /api/v1/owner/revenue` and only counts paid, non-cancelled, Booking-confirmed records. It fails closed until TV2 supplies an Owner–Venue ownership contract. Admin check-in management reads paginated `checkin_logs` audit records rather than inferring events from recent bookings.
- Customer detail and VNPay browser return resolve Payment by booking ID. Return verifies the signature but never updates payment state; the page reads Payment and Booking independently, including the distinct `CONFIRMATION_PENDING` and `CONFIRMED` states. Configure optional `VNPAY_FRONTEND_RETURN_URL` to the Customer payment page for browser redirect. Sandbox E2E still requires valid Sandbox settings and a public HTTPS callback tunnel.

Bootstrap 5.3.3, Bootstrap Icons 1.11.3, QRCode.js 1.0.0 and html5-qrcode 2.3.8 are vendored under `assets/vendor/` with their licenses. UI, QR generation, and scanner code load without CDN/network access. Webcam use still requires browser permission and HTTPS or localhost. No build step or frontend framework is used.
