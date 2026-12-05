# Sport Court Booking

## Table of contents

1. [Project overview](#project-overview)
2. [Features and roles](#features-and-roles)
3. [Architecture](#architecture)
4. [Technology](#technology)
5. [Prerequisites](#prerequisites)
6. [Quick start](#quick-start)
7. [Setup menu](#setup-menu)
8. [Demo accounts](#demo-accounts)
9. [Application URLs](#application-urls)
10. [External services](#external-services)
11. [QR check-in and Demo Check-in Mode](#qr-check-in-and-demo-check-in-mode)
12. [Services and ports](#services-and-ports)
13. [Start, stop, and restart](#start-stop-and-restart)
14. [Logs and troubleshooting](#logs-and-troubleshooting)
15. [Project structure](#project-structure)
16. [Testing](#testing)
17. [Documentation](#documentation)

## Project overview

Sport Court Booking is a local development system for finding sports venues, reserving court time, processing payments, and managing court operations. One shared web frontend serves Customers, Owners, and Admins. Four FastAPI services own separate databases and communicate through HTTP APIs; Nginx serves the frontend and routes public API requests.

## Features and roles

- **Customer:** register and sign in, browse venues/courts and availability, select multiple slots for one court/date, create a booking, pay through MOCK or configured VNPay, review bookings, cancel eligible bookings, and present a booking QR.
- **Owner:** manage owned venues, courts, schedules and media; soft-deactivate/reactivate eligible unheld time slots; review bookings and revenue; create walk-in bookings; scan booking QRs; report issues and complete eligible checked-in bookings.
- **Admin:** manage users and the shared sports/venue/court catalogue, and review system bookings, payments, check-ins, and reports supported by the APIs.

The API remains authoritative for identity, ownership, availability, prices, payment state, and booking transitions. Implementation and limitations are described in the [system report](docs/Sport_Court_Booking_System_Report.md).

## Architecture

Components are Auth/User, Court, Booking, Payment, Nginx Gateway, Prometheus, Grafana, and a shared HTML/CSS/vanilla-JavaScript frontend. Prometheus scrapes HTTP request counts and latency from the four FastAPI services. Each service has its own MySQL database; cross-service IDs are logical references, not cross-database foreign keys.

## Technology

- Python 3, FastAPI, SQLAlchemy, and Pydantic.
- MySQL 8.0, one database per service.
- Nginx 1.27 Alpine API Gateway and static frontend host.
- Prometheus metrics collection and Grafana dashboards for the four API services.
- HTML, Bootstrap, CSS, and vanilla JavaScript.
- Docker Compose, Mailpit, optional Google Identity Services, VNPay, and Cloudinary.

## Prerequisites

- Docker Desktop with its Linux engine and Docker Compose v2.
- Git.
- Windows: Command Prompt or PowerShell for `setup.bat`.
- Linux/macOS: Bash, Docker Compose v2, and OpenSSL or Python 3 for first-run local secret generation.
- Python and Node are needed only for running tests locally; service images install their own dependencies.

## Quick start

```sh
git clone <repository-url>
cd Sport-Court-Booking
```

Run the setup script from any directory:

```bat
setup.bat
```

```bash
chmod +x setup.sh
./setup.sh
```

On first run, Setup copies `.env.example` to `.env`, generates private local secrets, builds and starts Compose services, waits for the migration and demo-seed jobs, waits for health checks, displays demo accounts, then opens the menu. Default operation uses Mailpit and supports MOCK payment without Gmail, Google, VNPay, or Cloudinary credentials. Cloudinary uploads and optional external sign-in/payment/email require their respective configuration.

Setup never overwrites an existing `.env`. If required values are missing from an existing file, it reports that and stops before Compose startup. Compose startup may create missing project resources and runs the configured migration/seed one-shot containers; it does not remove volumes.

## Setup menu

Both scripts offer the same actions:

| Option | Action |
| --- | --- |
| 1 | Open Management UI (sign-in appears when no session exists) |
| 2 | Open Customer sign-in |
| 3 | Open Mailpit inbox |
| 4 | Display demo accounts |
| 5 | Configure Booking email: local Mailpit or real Gmail SMTP |
| 6 | Configure Google Login Client ID or disable Google Login |
| 7 | Configure VNPay Sandbox |
| 8 | Configure Cloudinary |
| 9 | Enable/disable Demo Check-in Mode |
| 10 | Stop this Compose project after confirmation, keeping named volumes |
| 0 | Exit without stopping services |

Configuration prompts update only their corresponding `.env` keys and preserve unrelated lines. Secret inputs are hidden and are not printed. A configuration change offers to recreate only the consuming service with `--no-deps`; declining leaves the value saved but unapplied until that service is recreated. A normal container restart does not reload changed environment values.

To open Setup again later, run `setup.bat` on Windows or `chmod +x setup.sh && ./setup.sh` on Linux/macOS. Startup/health checks run before the menu; choosing `0` does not stop services. To start a stopped project, rerun Setup; it reuses the Compose project and retains named volumes.

## Demo accounts

The current demo seed defines six local development accounts. Each uses `password123`; Auth stores hashes, not plaintext.

| Role | Email |
| --- | --- |
| Admin | `admin@courtbook.com` |
| Owner | `owner@courtbook.com` |
| Owner | `owner2@courtbook.com` |
| Customer | `customer@courtbook.com` |
| Customer | `customer2@courtbook.com` |
| Customer | `customer3@courtbook.com` |

Never use demo credentials in production.

## Application URLs

With default ports:

- Customer sign-in: <http://localhost:8080/customer/sign-in.html>
- Customer home: <http://localhost:8080/customer.html>
- Owner/Admin Management: <http://localhost:8080/management/index.html>
- Auth API docs: <http://localhost:8001/docs>
- Court API docs: <http://localhost:8002/docs>
- Booking API docs: <http://localhost:8003/docs>
- Payment API docs: <http://localhost:8004/docs>
- Grafana dashboard: <http://localhost:3000> (default local login: `admin` / `admin`)
- Prometheus: <http://localhost:9090>
- Mailpit inbox: <http://localhost:8025>

Host ports can be changed in `.env`; the Setup menu reads published ports from Compose when opening pages.

## External services

External integrations are optional. Keep credentials in the ignored root `.env`; never paste them into source, screenshots, issues, or reports. Setup menu options 5–8 configure the matching values without exposing secret inputs.

### Google Login

1. In Google Cloud Console, create an OAuth client with application type **Web application**.
2. Add the browser origin to **Authorized JavaScript origins**. With the default Gateway use `http://localhost` and `http://localhost:8080`; add the exact origin if `GATEWAY_HOST_PORT` differs.
3. Set `GOOGLE_CLIENT_ID` to the Web Client ID (or use Setup menu option 6). This application sends a Google Identity Services credential to Auth for server-side verification. The current code does not read a Google client secret or use a custom OAuth redirect URI, so do not add a redirect URI unless the implementation changes to a redirect-based flow.
4. Verify that the sign-in page reports Google Login enabled and that Auth accepts a valid credential. Leave `GOOGLE_CLIENT_ID` blank (or choose Disable in option 6) to disable Google Login; password login remains available.

Google's setup guide explains Web Client IDs and authorized JavaScript origins: [Google Identity Services setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid).

### VNPay Sandbox

Obtain a Sandbox merchant Terminal Code and Hash Secret through VNPay's merchant onboarding. Keep MOCK available for local testing without an external transaction. The Payment Service reads:

| Variable | Purpose |
| --- | --- |
| `VNPAY_TMN_CODE` | Sandbox merchant terminal code |
| `VNPAY_HASH_SECRET` | Server-side callback/URL signing secret |
| `VNPAY_PAYMENT_URL` | Sandbox payment page; `.env.example` supplies the Sandbox default |
| `VNPAY_RETURN_URL` | Browser return endpoint: `https://<NGROK_HTTPS_DOMAIN>/api/v1/payments/vnpay/return` |
| `VNPAY_IPN_URL` | Server-to-server notification endpoint: `https://<NGROK_HTTPS_DOMAIN>/api/v1/payments/vnpay/ipn` |
| `VNPAY_FRONTEND_RETURN_URL` | Local result page, normally `http://localhost:8080/customer/booking-payment.html` |

To expose callbacks during local development, start ngrok with `ngrok http 8080`: the Gateway receives the public HTTPS traffic and proxies both Payment callback routes. Replace `<NGROK_HTTPS_DOMAIN>` with the generated host. The tunnel must remain online while callbacks are expected. Also register the IPN URL separately in the VNPay Sandbox Merchant/Terminal configuration; setting `.env` does not register it with VNPay. The Return URL is a browser redirect and displays a result; the IPN is the server-to-server notification used to update payment state. The application verifies signed data, and a browser redirect alone must not be treated as proof of payment. See [VNPay payment integration](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) and [VNPay Return/IPN FAQ](https://sandbox.vnpayment.vn/apis/docs/faqs/).

Use Setup menu option 7 to enter values. Do not claim a successful transaction until a verified Sandbox flow has actually completed.

### Cloudinary

Create a Cloudinary account and obtain its Cloud Name, API Key, and API Secret from the Cloudinary Console's API Keys settings. Configure `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET` (Setup menu option 8). The Court Service performs authenticated server-side uploads; use a key/account with permission to create/upload image assets. Keep the API Secret server-side. Verify with one non-sensitive test image through the existing Venue/Court upload UI and confirm the API returns a secure hosted URL; an HTTP error is a failed upload, not a success. See [Cloudinary upload documentation](https://cloudinary.com/documentation/upload_images) and [finding credentials](https://cloudinary.com/documentation/developer_onboarding_faq_find_credentials).

### Gmail SMTP

Real email is optional. For Gmail SMTP, configure a Gmail address and an App Password for an account with 2-Step Verification enabled; do not use the normal account password. Setup menu option 5 writes `BOOKING_SMTP_HOST=smtp.gmail.com`, port `587`, username, App Password, sender, and STARTTLS setting. The Booking Service consumes `BOOKING_SMTP_HOST`, `BOOKING_SMTP_PORT`, `BOOKING_SMTP_USERNAME`, `BOOKING_SMTP_APP_PASSWORD`, `BOOKING_SMTP_FROM`, and `BOOKING_SMTP_STARTTLS`. Recreate Booking Service when prompted so it receives changed environment values. Verify delivery only with a controlled test recipient. See [Google App Password requirements](https://support.google.com/mail/answer/185833).

### Mailpit

Mailpit is the default local SMTP capture service: the Booking Service connects to `mailpit:1025`, and the inbox is at <http://localhost:8025> by default. Use Setup menu option 5 → local Mailpit, trigger an email-producing test flow, and inspect the captured message. Mailpit stores messages for local inspection; it does **not** deliver mail to external recipients. Default Mailpit ports are documented in its [configuration guide](https://mailpit.axllent.org/docs/configuration/).

## QR check-in and Demo Check-in Mode

After successful payment and Booking confirmation, a Customer can view a booking QR. An authorized Owner scans/submits the token. Booking checks payment and booking state, QR validity and one-time use, and verifies venue ownership.

Normal mode enforces the configured QR check-in time window. `BOOKING_DEMO_CHECKIN_MODE=false` by default. Option 9 updates `.env` and offers to recreate Booking Service. Enabled mode bypasses only the time-window check; payment, required booking status, token validity, ownership, and one-time-use checks remain enabled. This is a Booking Service setting, not a per-booking/user setting.

## Services and ports

| Service | Responsibility | Default host port |
| --- | --- | ---: |
| `nginx-gateway` | Static frontend and public API routing | 8080 |
| `auth-service` | Login, registration, profiles, JWT, roles | 8001 |
| `court-service` | Sports, venues, courts, schedules, slots, HOLD, media | 8002 |
| `booking-service` | Booking lifecycle, Customer/Owner operations, QR, notifications | 8003 |
| `payment-service` | Payments, attempts, MOCK/VNPay, callbacks | 8004 |
| `prometheus` | Scrapes metrics from the four API services | 9090 |
| `grafana` | Service monitoring dashboard | 3000 |
| `mailpit` | Local SMTP capture and inbox UI | 1025 / 8025 |
| Four `*-db` services | Separate MySQL 8.0 databases, internal network only | — |

## Start, stop, and restart

From the repository root:

```sh
docker compose up -d --build
docker compose ps
docker compose restart auth-service court-service booking-service payment-service nginx-gateway mailpit
docker compose stop
```

`docker compose stop` retains volumes. Do not use `docker compose down -v`; that deletes persistent project data. Rerunning Setup starts the existing Compose project and waits for health; Compose may also run configured migration and demo-seed dependencies. Migrations are version/checksum tracked, and demo seed is designed for sequential reruns. Setup does not reset volumes or clear existing data.

## Logs and troubleshooting

```sh
docker compose ps
docker compose logs --tail 100 booking-service
docker compose logs --tail 100 db-migrations
docker compose logs --tail 100 demo-seed
```

- **Docker unavailable:** start the engine and check `docker version` and `docker compose version`.
- **Existing `.env` rejected:** Setup leaves it unchanged; fix the named setting privately and rerun.
- **Unhealthy service:** inspect `docker compose ps` and the service logs. Setup does not remove data on failure.
- **Migration error:** inspect schema and migration output before retrying. MySQL DDL may partially apply; do not blindly replay a failed migration.
- **Cloudinary upload rejected:** verify the API key has upload/create permission and the Court service has the expected configuration.
- **VNPay callback missing:** local callbacks need public HTTPS routing to the configured Gateway paths.

## Project structure

```text
database/                  Per-service schema, migrations, and demo seed
docs/                      Comprehensive system report and diagrams
frontend/                  Shared Customer and Management application
gateway/                   Nginx public routing
services/auth-service/     Authentication, users, JWT, and roles
services/court-service/    Sports, venues, courts, schedules, and HOLD
services/booking-service/  Booking lifecycle, QR, check-in, and notifications
services/payment-service/  Payment processing and callbacks
scripts/                   Cross-platform setup configuration helpers
docker-compose.yml         Local multi-service stack
setup.bat, setup.sh        Windows and Bash setup menus
```

## Testing

Backend tests (install each service's `requirements.txt` first). Run each suite from its service directory so that its local `pytest.ini` and `app` package are selected:

```sh
(
  cd services/auth-service
  python -m pytest tests -q
)
(
  cd services/court-service
  python -m pytest tests -q
)
(
  cd services/booking-service
  python -m pytest tests -q
)
(
  cd services/payment-service
  python -m pytest tests -q
)
```

Install dependencies separately in each service environment, for example:

```sh
python -m pip install -r services/court-service/requirements.txt
```

Frontend and setup checks:

```sh
node --test frontend/tests/*.test.js
node --check frontend/management/assets/js/app.js
bash -n setup.sh
bash -n scripts/setup-config.sh
docker compose config --quiet
git diff --check
```

Service tests primarily use isolated fixtures/mocks. They do not establish live provider or browser E2E success; see the system report for evidence and limitations.

## Documentation

- [Comprehensive system report](docs/Sport_Court_Booking_System_Report.md)
- [System diagrams](docs/diagrams/)
