# Development Seed Data

This guide describes the deterministic development-only seed and database initialization process. It does not authorize resetting or deleting a database volume.

## Demo identities

`database/seeds/auth_demo.sql` synchronizes this fixed local demo set. Password hashes use the same PBKDF2-SHA256 parameters (310,000 iterations) as Auth's `hash_password()` implementation. The password itself is not stored in the SQL file or database.

| Role | Demo email | Name | Phone | LOCAL DEMO ONLY password |
| --- | --- | --- | --- | --- |
| ADMIN | `admin@courtbook.com` | CourtBook Admin | — | `password123` |
| OWNER 1 | `owner@courtbook.com` | CourtBook Owner | — | `password123` |
| OWNER 2 | `owner2@courtbook.com` | CourtBook Owner Two | — | `password123` |
| CUSTOMER 1 | `customer@courtbook.com` | Nguyễn Minh Anh | `0900000002` | `password123` |
| CUSTOMER 2 | `customer2@courtbook.com` | Trần Quốc Bảo | `0900000003` | `password123` |
| CUSTOMER 3 | `customer3@courtbook.com` | Lê Thu Hà | `0900000004` | `password123` |

These public test credentials are only for disposable local development, never production. The idempotent seed updates these exact six demo email addresses so their role, active state and password hash stay aligned; it does not update other users. Court ownership is assigned using the actual Auth IDs looked up by the seed runner, not assumed numeric IDs. `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD` optionally add a separate bootstrap Admin.

## Seed ownership and contents

| Data | Service owner | SQL source | Result |
| --- | --- | --- | --- |
| Auth schema | Auth | `database/auth/001_create_auth_schema.sql`, `database/auth/002_seed_demo_users.sql` | Auth user table and historical initial accounts |
| Demo accounts, sports, venues, courts, and slots | Auth/Court | `database/seeds/auth_demo.sql`, `database/seeds/court_demo.sql`, `database/seed_demo.sh` | Six demo users, two Owners with two venues each, multiple courts per venue, and up to 30 days of available slots |
| Booking, child booking slots, QR/check-in/email records | Booking | `database/booking/*.sql` | Empty transaction tables; create records through APIs |
| Payment, attempts, notification records | Payment | `database/payment/*.sql` | Empty transaction tables; create records through APIs |

Court has no separate operating-schedule table: available hours are represented by `time_slots`. The demo seed offers up to eight one-hour `AVAILABLE` slots per day (08:00–16:00) across 30 rolling HCMC calendar days. It skips slot starts already in the past and any time interval overlapping an existing slot. It never updates or deletes existing schedule rows. Since the current schema has no configured opening-hours rule, 08:00–16:00 is demo data, not a declared business-hours policy. Court slot status defaults to `AVAILABLE`.

The two existing demo venues belong to Owner 1, and two additional demo venues belong to Owner 2. The seed only changes ownership of the two named legacy demo venues; it does not change unrelated venues. Sports and court records use stable names and existence checks rather than assuming Auth user IDs. Slot seeding checks interval overlap and preserves existing schedules. The seed is safe for sequential repeats; run only one demo seed process at a time because concurrent `NOT EXISTS` checks do not prevent race conditions.

No Booking or Payment rows are seeded. This avoids fabricated transactions and revenue. Exercise regular and walk-in flows through the authenticated APIs so holds, prices, payment notifications, QR eligibility, and audit records are created consistently.

## Initialization and migration tracking

Use the repository root `.env.example` as the single Compose configuration template. After copying it to `.env` and setting local secrets, run:

```powershell
docker compose up -d --build
```

Compose waits until MySQL health checks pass, runs `db-migrations`, then runs the `demo-seed` one-shot service. The seed queries Auth for the two actual Owner IDs and supplies those numeric IDs to the Court seed in the same SQL session. Auth and Court start after seed completion. On an already-running stack, run the idempotent seed explicitly with `docker compose run --rm demo-seed`; do not rerun SQL manually. The migration runner applies SQL files from each service directory in lexical order and records each version, SHA-256 checksum, and status. A later startup skips files recorded as `APPLIED` only when their checksum still matches.

If a process fails after marking a migration `APPLYING`, startup stops and requires manual schema review. MySQL DDL may implicitly commit, so the runner deliberately does not retry a partial migration. Do not delete the ledger row or rerun a migration until the actual schema has been inspected and a recovery plan approved. A database that predates the migration ledger is not automatically baselined: compare its schema with all SQL files and establish a reviewed baseline before attaching the runner.

The runner order is Auth schema and legacy initial users; Court schema; Booking schema followed by 005, 006, and 007; Payment schema followed by 002, 003, and 004. MySQL initialization and migrations are distinct from SQLAlchemy `create_all()`: `create_all()` can create missing tables at service startup but does not update existing table definitions or apply these versioned SQL files.

`docker compose down` retains named volumes. Do not use `docker compose down -v` as a refresh or routine shutdown. Reinitializing a database requires explicit authorization and verification that only disposable project volumes are affected; never reset a shared or non-disposable database.

## Safe verification

1. Check `docker compose ps`; confirm migrations and demo seed completed successfully and services are healthy.
2. Inspect migration metadata and schema metadata without querying transaction or personal records.
3. Sign in through the real Auth API with all six local demo accounts above.
4. Use public APIs to verify the four demo venues, courts, and future slots. The seed preserves existing slots and only adds intervals that do not overlap.
5. Create Booking and Payment data through normal APIs in a disposable local environment. Do not insert historical payment rows to populate revenue reports.
6. Open Mailpit at `http://localhost:8025` to inspect locally captured confirmation email. Mailpit does not deliver messages externally.

## External integration configuration

- **Mailpit:** Compose runs Mailpit by default. Booking uses `mailpit:1025` with no SMTP authentication or TLS; messages are local captures. The web UI binds to loopback at `http://localhost:8025`.
- **Gmail SMTP:** Booking accepts `BOOKING_SMTP_HOST`, `BOOKING_SMTP_PORT`, `BOOKING_SMTP_USERNAME`, `BOOKING_SMTP_APP_PASSWORD`, `BOOKING_SMTP_FROM`, and `BOOKING_SMTP_STARTTLS`. Username/password must be supplied together. Keep the Gmail App Password only in ignored `.env`; do not trigger a real send unless intended.
- **Google sign-in:** The browser requests `GET /api/v1/auth/config`, loads Google Identity Services if `GOOGLE_CLIENT_ID` is configured, then posts its credential to `POST /api/v1/auth/google`. Ordinary email/password login is independent. This implementation uses the GIS credential callback rather than a server OAuth redirect callback; authorize the local JavaScript origin `http://localhost:8080` in Google Cloud when enabling it.
- **Cloudinary:** Court reads `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, and `CLOUDINARY_API_SECRET`. The upload endpoint configures the SDK only after upload input validation; missing credentials return a configuration error and provider upload errors return HTTP 502. Other Court features do not require Cloudinary.
- **VNPay:** Payment reads `VNPAY_TMN_CODE`, `VNPAY_HASH_SECRET`, `VNPAY_PAYMENT_URL`, `VNPAY_RETURN_URL`, and `VNPAY_IPN_URL`. It generates a URL at `/api/v1/payments/{payment_id}/vnpay/create-url`, receives browser returns at `/api/v1/payments/vnpay/return`, and processes IPN at `/api/v1/payments/vnpay/ipn`. Its browser return does not set payment state; the signed IPN does. MOCK payment remains the local option when VNPay credentials are absent.

MOCK simulation is exposed by the current Payment API to authenticated customers; this codebase does not show an environment-mode gate on that route. Treat it as development functionality and do not expose the service as a production payment system without a separately reviewed restriction.
