# Sport-Court-Booking

Sports Court Booking is a local SOA development project with FastAPI services, one MySQL database per service, an Nginx Gateway, and a shared HTML/CSS/JavaScript frontend.

## Start the development system

Prerequisites: Docker Desktop with Docker Compose v2. From a fresh clone:

1. Copy the root `.env.example` to `.env`.
2. Replace the local database passwords, `JWT_SECRET_KEY`, and `INTERNAL_TOKEN`. Use URL-safe characters in the database passwords because Compose builds the MySQL URLs from them. Keep `.env` private.
3. Run the single startup command:

   ```powershell
   docker compose up -d --build
   ```

Compose starts the four MySQL databases and Mailpit, waits for database health checks, then runs the one-shot `db-migrations` and `demo-seed` services. Migrations are recorded by version/checksum in each database. The demo seed synchronizes only its six documented Auth demo accounts, adds the two demo venues for the second Owner, and fills a rolling 30-day Court schedule without overlapping or modifying existing slots. Auth and Court start after the seed completes; Booking, Payment, and Gateway follow their health dependencies.

Open the application through the Gateway at <http://localhost:8080>. Backend host ports are Auth 8001, Court 8002, Booking 8003, and Payment 8004. Containers call one another by Compose service name and internal port. MySQL ports are not published to the host.

Check startup with `docker compose ps` and `docker compose logs db-migrations demo-seed auth-service court-service booking-service payment-service nginx-gateway mailpit`. The health endpoint is `/health` on each backend service. The local Mailpit inbox is <http://localhost:8025> and SMTP is available to Booking at `mailpit:1025`; it captures messages locally and does not send them to real mailboxes.

## Local demo accounts

The post-migration demo seed creates or synchronizes these local-only demo identities. Passwords are hashed with Auth's PBKDF2-SHA256 implementation. Do not reuse these passwords outside a disposable local development environment.

| Role | Email | Demo name and phone | Local-only password |
| --- | --- | --- | --- |
| Admin | `admin@courtbook.com` | CourtBook Admin | `password123` |
| Owner 1 | `owner@courtbook.com` | CourtBook Owner | `password123` |
| Owner 2 | `owner2@courtbook.com` | CourtBook Owner Two | `password123` |
| Customer 1 | `customer@courtbook.com` | Nguyễn Minh Anh · `0900000002` | `password123` |
| Customer 2 | `customer2@courtbook.com` | Trần Quốc Bảo · `0900000003` | `password123` |
| Customer 3 | `customer3@courtbook.com` | Lê Thu Hà · `0900000004` | `password123` |

These are LOCAL DEMO ONLY credentials for disposable development environments; never use them in production. Passwords are stored as Auth-compatible PBKDF2-SHA256 hashes, not plaintext. The seed resolves Owner IDs by email when assigning Court venues. `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD` are optional settings for an additional bootstrap administrator; leave them blank to use the demo Admin.

## Database initialization and upgrades

The `db-migrations` one-shot service reads `database/auth/`, `database/court/`, `database/booking/`, and `database/payment/`. A successful file is recorded with a SHA-256 checksum and will be skipped on later startup. If a file changes after it was applied, or a process stops with a migration marked `APPLYING`, startup fails closed. MySQL DDL can commit implicitly, so inspect the affected schema and plan a deliberate repair; do not blindly rerun a partially applied migration.

When a new migration file is added after the stack is already running, run `docker compose run --rm db-migrations` after reviewing the migration and confirming the target databases are approved. This explicitly invokes the one-shot runner; it skips matching `APPLIED` versions and applies new files. It never resets database volumes.

The migration order is Auth schema, Court schema, Booking base schema then migrations 005–007, and Payment schema then migrations 002–004. Demo identities and rolling Court schedules are seeded by `database/seed_demo.sh` after migrations. That seed is safe to run sequentially again with `docker compose run --rm demo-seed`; it never creates Booking or Payment transaction rows. Use service APIs to create test transactions rather than inserting fake historical revenue.

The migration ledger is designed for fresh databases and databases already managed by this runner. A pre-existing database without a ledger must be inventoried and reconciled with the exact current schema before enabling the runner; it is not automatically baselined. Back up non-disposable data before any approved schema upgrade. The runner does not drop or reset tables.

`docker compose down` stops the stack while retaining database and upload volumes. Never use `docker compose down -v` for routine shutdown: it deletes project volumes. To intentionally start from empty local development databases, remove only the four confirmed project DB volumes after checking the Compose project; the Court upload volume is separate.

## Optional integrations

- Cloudinary media upload requires `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET`; without valid credentials, media upload is unavailable while other features continue to work.
- Confirmation email is captured by local Mailpit by default. For Gmail, set `BOOKING_SMTP_HOST`, `BOOKING_SMTP_PORT`, `BOOKING_SMTP_USERNAME`, `BOOKING_SMTP_APP_PASSWORD`, `BOOKING_SMTP_FROM`, and `BOOKING_SMTP_STARTTLS`. Gmail credentials are optional and must never be committed. Do not use a real-send test unless explicitly intended.
- Google sign-in requires `GOOGLE_CLIENT_ID`.
- VNPay requires its sandbox merchant code, hash secret, and callback URLs. Without these values, MOCK payment remains available; VNPay initialization reports missing configuration.

Optional integration secrets are passed only to the service that uses them. Never commit `.env` or real credentials.

## Tests

Each backend has a suite under `services/<service>/tests`. Install that service's `requirements.txt`, change directory to `services/<service>`, then run `python -m pytest tests -q` (for example, in PowerShell: `Set-Location services/booking-service; python -m pytest tests -q`). Frontend API tests can be run from the repository root with `node --test frontend/tests/*.test.js`; syntax can be checked with `node --check <script>`. Unit and mocked tests are not substitutes for live Gateway or browser testing.
