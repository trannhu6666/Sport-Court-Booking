# TV3 frontend

Static HTML, CSS and vanilla JavaScript for the Customer website and the reused Owner/Admin Management Web. Customer remains a separate responsive booking experience. Owner and Admin use the original management renderer and stylesheet in `management/`; its demo data and demo modules are excluded.

## Entry points

| Role | Entry | Main pages |
|---|---|---|
| Customer | `customer.html` | Booking history, payment, detail, QR ticket and check-in result |
| Owner | `owner.html` | Management SPA: dashboard, venues/courts, schedule, bookings, QR check-in, revenue and settings |
| Admin | `admin.html` | Management SPA: dashboard, users, venue registry, schedule, bookings, check-in audit and settings |

Owner/Admin menu items use the original Management Web hash-navigation, so pages switch inside one application. The source at `docs/ui-reference/management-web/` is read-only. SOA-specific API adapters live in `frontend/management/assets/js/`.

## Run locally

From the repository root:

```powershell
python -m http.server 5500 --directory frontend
```

Open `http://localhost:5500/customer.html`, `owner.html`, or `admin.html`. Management requires an actual Auth Service sign-in and role claim; no preview identity is included.

## Service routing and current limits

Local development defaults are Auth `8000`, Booking `8001`, Payment `8002`, and provisional Court `8003`, configured in `management/assets/js/config.js`. TV1 still needs to confirm Auth routes/JWT handoff, and TV2 still needs to confirm Court routes and ownership behavior. Booking and Payment requests use API Contract v2. Cross-service browser access also requires an approved gateway or service CORS configuration.

TV3 owner booking, check-in, revenue and Admin booking/audit pages render real API responses and show empty/error states when unavailable. Venue ownership is always checked server-side. Do not paste tokens into the page or treat a VNPay Return URL as payment confirmation. Customer forms do not ask for `slot_id` or `hold_id`; a real Court selection flow is still needed before booking creation can start.

Bootstrap 5.3.3, Bootstrap Icons 1.11.3, QRCode.js 1.0.0 and html5-qrcode 2.3.8 are local under `assets/vendor/`, with their licenses. The browser UI has no build step.
