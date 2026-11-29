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

Compose starts the four MySQL databases, waits for their health checks, then runs the one-shot `db-migrations` service. It applies each SQL file once in lexical order per service database and records its version and checksum in that database's `schema_migrations` table. Auth, Court, Booking, and Payment start only after the migration job succeeds; the Gateway waits for all four services to become healthy.

Open the application through the Gateway at <http://localhost:8080>. Backend host ports are Auth 8001, Court 8002, Booking 8003, and Payment 8004. Containers call one another by Compose service name and internal port. MySQL ports are not published to the host.

Check startup with `docker compose ps` and `docker compose logs db-migrations auth-service court-service booking-service payment-service nginx-gateway`. The health endpoint is `/health` on each backend service.

## Local demo accounts

The Auth SQL seed creates these local-only demo identities on a fresh database. Passwords are hashed with Auth's PBKDF2-SHA256 implementation. Do not reuse these passwords outside a disposable local development environment.

| Role | Email | Local-only password |
| --- | --- | --- |
| Admin | `admin@courtbook.com` | `LocalAdmin!2026` |
| Customer | `customer@courtbook.com` | `LocalCustomer!2026` |
| Owner | `owner@courtbook.com` | `LocalOwner!2026` |

On a fresh Auth database these are inserted as IDs 1, 2, and 3, respectively. The Court demo venues are assigned to Owner ID 3. `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD` are optional settings for creating an additional bootstrap administrator; leave them blank to use the documented demo Admin.

## Database initialization and upgrades

The `db-migrations` one-shot service reads `database/auth/`, `database/court/`, `database/booking/`, and `database/payment/`. A successful file is recorded with a SHA-256 checksum and will be skipped on later startup. If a file changes after it was applied, or a process stops with a migration marked `APPLYING`, startup fails closed. MySQL DDL can commit implicitly, so inspect the affected schema and plan a deliberate repair; do not blindly rerun a partially applied migration.

When a new migration file is added after the stack is already running, run `docker compose run --rm db-migrations` after reviewing the migration and confirming the target databases are approved. This explicitly invokes the one-shot runner; it skips matching `APPLIED` versions and applies new files. It never resets database volumes.

The current initialization order is Auth schema and demo identities; Court schema and catalogue/next-day slots; Booking base schema, then migrations 005, 006, and 007; Payment schema, then migrations 002, 003, and 004. Payment/Booking transaction records are intentionally not seeded. Use service APIs to create test transactions rather than inserting fake historical revenue.

The migration ledger is designed for fresh databases and databases already managed by this runner. A pre-existing database without a ledger must be inventoried and reconciled with the exact current schema before enabling the runner; it is not automatically baselined. Back up non-disposable data before any approved schema upgrade. The runner does not drop or reset tables.

`docker compose down` stops the stack while retaining database and upload volumes. Never use `docker compose down -v` for routine shutdown: it deletes project volumes. To intentionally start from empty local development databases, remove only the four confirmed project DB volumes after checking the Compose project; the Court upload volume is separate.

## Optional integrations

- Cloudinary media upload requires `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET`.
- Confirmation email requires the `BOOKING_SMTP_*` values. If they are blank, delivery is not configured and a confirmation attempt is recorded as failed; no SMTP email is sent.
- Google sign-in requires `GOOGLE_CLIENT_ID`.
- VNPay requires its sandbox merchant code, hash secret, and callback URLs. Without these values, the MOCK payment method is available for local testing, while VNPay initialization reports that configuration is missing.

Optional integration secrets are passed only to the service that uses them. Never commit `.env` or real credentials.

## Tests

Each backend has a suite under `services/<service>/tests`. Install that service's `requirements.txt`, change directory to `services/<service>`, then run `python -m pytest tests -q` (for example, in PowerShell: `Set-Location services/booking-service; python -m pytest tests -q`). Frontend API tests can be run from the repository root with `node --test frontend/tests/*.test.js`; syntax can be checked with `node --check <script>`. Unit and mocked tests are not substitutes for live Gateway or browser testing.
