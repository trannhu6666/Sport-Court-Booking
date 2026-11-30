# Sport-Court-Booking

## Table of contents

- [Project overview](#project-overview)
- [System requirements](#system-requirements)
- [Quick start](#quick-start)
- [Environment configuration](#environment-configuration)
- [Accessing the application](#accessing-the-application)
- [Useful commands](#useful-commands)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)

## Project overview

Sport-Court-Booking is a local development system for discovering sports courts, booking time slots, taking payment, and managing venues. It uses four FastAPI services—Auth, Court, Booking, and Payment—with a separate MySQL database for each service. Nginx serves the shared Customer/Management web frontend and routes API requests. Mailpit captures development email locally.

## System requirements

- Docker Desktop with the Linux container engine and Docker Compose v2.
- Git to clone the repository.
- Windows users can run `setup.bat`. Git Bash, Linux, and macOS users can run `setup.sh` with Bash.
- Python and Node.js are only needed when running the optional service and frontend test suites locally.

## Quick start

Clone the repository and enter its directory:

```sh
git clone <repository-url>
cd Sport-Court-Booking
```

Run one setup script:

- Windows Command Prompt: `setup.bat`
- Git Bash, Linux, or macOS: `bash setup.sh`

The script creates `.env` from `.env.example` only when `.env` is absent, generates local values for required secrets, validates Docker/Compose, builds and starts the services, waits for migrations, seed, and health checks, then opens the management menu. An existing `.env` is preserved; correct missing or template settings and rerun Setup.

The Setup menu can show service logs, restart application services, stop the project while retaining volumes, start the databases and application in dependency order, and exit without stopping services. The one-shot migration and seed jobs are excluded from Restart/Start and are not rerun by those menu actions.

## Environment configuration

The sample file is `.env.example`. Setup creates a private `.env` from it on first run. Keep `.env` out of Git and do not share its contents.

The required local settings cover:

- MySQL database names, users, and passwords for Auth, Court, Booking, and Payment.
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, and the shared `INTERNAL_TOKEN`.
- Host ports and the Auth JWT issuer/lifetime.

Optional integrations are disabled or use local defaults unless configured:

- Cloudinary: `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`.
- Google sign-in: `GOOGLE_CLIENT_ID`.
- Gmail/SMTP: `BOOKING_SMTP_HOST`, `BOOKING_SMTP_PORT`, `BOOKING_SMTP_USERNAME`, `BOOKING_SMTP_APP_PASSWORD`, `BOOKING_SMTP_FROM`, `BOOKING_SMTP_STARTTLS`.
- Demo check-in: `BOOKING_DEMO_CHECKIN_MODE` defaults to `false`. Set it to `true` only for a local presentation; it bypasses the QR time window only. Payment, confirmed state, QR validity, venue ownership, and one-time use checks remain enabled. Recreate `booking-service` after changing it.
- VNPay sandbox: `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_RETURN_URL`, `VNPAY_IPN_URL`, `VNPAY_FRONTEND_RETURN_URL`.
- Optional bootstrap administrator: `AUTH_SEED_ADMIN_EMAIL`, `AUTH_SEED_ADMIN_PASSWORD`, `AUTH_SEED_ADMIN_NAME`.

Use URL-safe characters for database passwords because service connection URLs are assembled from Compose environment variables. Never commit real credentials or use demo credentials outside a disposable development environment.

After changing `.env`, recreate the affected service so Docker Compose applies the new environment, for example `docker compose up -d --no-deps payment-service`. A plain `docker compose restart` restarts the existing container without reloading changed environment variables.

## Accessing the application

With default ports, open:

- Customer: <http://localhost:8080/customer/customer.html>
- Owner/Admin Management: <http://localhost:8080/management/index.html>
- Auth, Court, Booking, and Payment API docs: <http://localhost:8001/docs>, <http://localhost:8002/docs>, <http://localhost:8003/docs>, and <http://localhost:8004/docs>.
- Local Mailpit inbox: <http://localhost:8025> (Booking sends development email to `mailpit:1025`).

The demo seed synchronizes six local-only accounts. Each uses `password123`:

| Role | Email |
| --- | --- |
| Admin | `admin@courtbook.com` |
| Owner | `owner@courtbook.com` |
| Owner | `owner2@courtbook.com` |
| Customer | `customer@courtbook.com` |
| Customer | `customer2@courtbook.com` |
| Customer | `customer3@courtbook.com` |

These credentials are for local development only. Auth stores password hashes, not plaintext passwords.

## Useful commands

Run from the repository root:

```sh
docker compose ps
docker compose logs --tail 100 <service>
docker compose restart auth-service court-service booking-service payment-service nginx-gateway mailpit
docker compose stop
```

`docker compose stop` and `docker compose down` retain named volumes. Do not add `-v` to routine stop commands; that removes the project's database and upload volumes. Setup runs the migration and seed one-shot services. To rerun only the demo seed after reviewing the target environment, use `docker compose run --rm demo-seed`; the seed is designed for sequential reruns and does not create Booking or Payment transactions.

Backend tests are under `services/<service>/tests`. After installing that service's `requirements.txt`, run `python -m pytest tests -q` from its directory. Frontend tests use Node's built-in runner: `node --test frontend/tests/*.test.js`. These automated tests do not replace live Gateway or browser testing.

## Project structure

```text
database/                  Per-service SQL, migrations, and demo seed
docs/                      Integration guides and architecture diagrams
frontend/                  Shared Customer and Management web application
gateway/                   Nginx routing configuration
services/auth-service/     Authentication, JWT, users, and roles
services/court-service/    Venues, courts, schedules, slots, and HOLD sessions
services/booking-service/  Booking lifecycle and notifications
services/payment-service/  Payment processing and callbacks
docker-compose.yml         Local multi-service development environment
setup.bat, setup.sh        Windows and Bash setup menus
```

## Troubleshooting

- **Docker unavailable:** Start Docker Desktop, wait for the Linux engine, then verify `docker version` and `docker compose version` before rerunning Setup.
- **Setup reports a missing or template setting:** Existing `.env` is preserved. Edit only the indicated setting, keep secrets private, and rerun the script.
- **A service is unhealthy:** Check `docker compose ps` and `docker compose logs <service>`. Setup does not reset volumes when a service fails.
- **A migration fails:** Read the migration runner output and inspect the affected database before attempting recovery. Do not blindly rerun a partially applied MySQL migration.
- **Host port conflict:** Change the corresponding `*_HOST_PORT`, `GATEWAY_HOST_PORT`, or Mailpit host-port setting in `.env`, then rerun Setup.
