# TV3 MySQL Integration and Backend Verification

Date: 2026-10-31
Branch: `feature/tv3-backend`

## Environment

- MySQL runs as Windows Service `MySQL80` (`Running`, automatic start), version `8.0.46`, on local port `3306`.
- Booking and Payment each load their service-local `.env`. The configured database names were inspected without printing usernames/passwords or other secrets.
- Booking connects to `soa_court_booking_db`; Payment connects to `soa_court_payment_db`.
- MySQL CLI was not available on `PATH`; verification used the services' SQLAlchemy/PyMySQL driver.
- No production database was reset, dropped, or seeded by these checks.

## Production schema verification

Both databases were inspected read-only and compared with the SQLAlchemy models. Every expected table and table column set matched. Each table has primary key `id`; the expected unique constraints and same-service foreign keys were present. `information_schema` reported zero cross-schema foreign keys.

| Database | Tables | Migration/schema evidence |
|---|---:|---|
| `soa_court_booking_db` | 4: `bookings`, `booking_qr_tokens`, `checkin_logs`, `email_logs` | Base schema and additive migration 005 columns (`customer_email`, `court_name`) are present. |
| `soa_court_payment_db` | 3: `payments`, `payment_attempts`, `payment_notifications` | Base schema, migration 003 outbox table, and migration 004 VNPay attempt columns/index are present. |

Relationship and constraint checks:

- Booking primary/unique keys: `bookings.id`; unique `booking_code` and `hold_id`.
- QR: `booking_qr_tokens.booking_id` is unique and references `bookings.id`; `token_hash` is unique. This enforces at most one token row per booking and a unique token hash.
- Check-in and email logs reference `bookings.id`; both tables are present in the Booking database.
- Payment: `payments.booking_id` is unique (one Payment row per booking); `payment_code` and initiation `idempotency_key` are unique.
- Attempts: `payment_attempts.payment_id` references `payments.id`; `(payment_id, attempt_no)` is unique; attempt idempotency key and nullable VNPay transaction reference are unique.
- Outbox: `payment_notifications.payment_id` is unique and references `payments.id`.
- There are no cross-service foreign keys. Runtime services continue to use their own databases.

## Application startup and API registration

Each service was started as a real Uvicorn process using its local `.env` on temporary verification ports, then stopped after checks. Both returned `/health` status `ok`; Booking registered 13 paths and Payment registered 10 paths in OpenAPI. The services do not expose database health through `/health`, so actual MySQL connectivity was verified separately with live `SELECT VERSION(), @@port, DATABASE()` and schema introspection through each service's configured credentials.

| Check | Result |
|---|---|
| Booking startup and health | PASS |
| Payment startup and health | PASS |
| Booking configured MySQL connection/schema | PASS |
| Payment configured MySQL connection/schema | PASS |
| SQLAlchemy column sets vs live schema | PASS |
| API route registration | PASS |

## Isolated MySQL concurrency tests

Two new empty test databases were created; they are separate from production data and were not dropped or reset:

- `soa_court_booking_test_db` (4 model tables)
- `soa_court_payment_test_db` (3 model tables)

The following endpoint concurrency checks ran against these MySQL databases. Identity, Booking-to-Payment context, and Owner-to-Venue checks used test-only adapters; these results are isolated service tests, not Auth/Court integration evidence.

| Test | Result | Observation |
|---|---|---|
| Concurrent Payment initiation for the same booking and same idempotency key | PASS | Both calls returned the same single Payment ID. |
| Concurrent identical successful Payment attempt | PASS | One successful attempt row and one outbox row were persisted; the repeated key replayed the same result. |
| Duplicate Payment insert for an existing booking | PASS | MySQL unique constraint rejected the insert and rollback left no duplicate row. |
| Concurrent use of one Booking QR | PASS | One request returned 200 and transitioned the booking to `CHECKED_IN`; the other returned 409. Exactly one success check-in log was recorded. |
| Booking payment-result state transitions | PASS | On MySQL, successful Court adapter test result moved `PENDING_PAYMENT` to `CONFIRMED`; simulated Court failure durably retained `CONFIRMATION_PENDING`. Email delivery was stubbed in this isolated test. |

The test databases retain their test records for inspection. No production rows were used for concurrency tests.

## Regression and static checks

| Command | Result |
|---|---|
| Booking `python -m pytest tests -q` | PASS — 30 passed |
| Payment `python -m pytest tests -q` | PASS — 28 passed |
| Booking `python -m compileall -q app tests` | PASS |
| Payment `python -m compileall -q app tests` | PASS |
| JavaScript `node --check` for Customer and dashboard modules | PASS |
| `git diff --check` | PASS |

Test output includes existing Python datetime and Starlette/httpx deprecation warnings; no test failures remain.

## TV1/TV2 limits

- TV1 Auth Service and confirmed JWT/role/key contract are not present. API concurrency tests overrode identity only inside test fixtures; production JWT verification was not bypassed.
- TV2 Court Service and confirmed hold/confirm/release and Owner–Venue ownership contracts are not present. Tests used test adapters. Owner revenue/check-in cannot be claimed as cross-service E2E; the production ownership adapter remains fail-closed.
- VNPay Sandbox transaction E2E and SMTP delivery were not part of this MySQL verification.

## Bugs fixed

- No application code defect required a fix in this verification task. The local `.env` files and database targets matched the intended service databases; their secret values were not displayed or changed.

## Files changed and Git status

- Added this report: `docs/tv3-mysql-test-report.md`.
- No Booking/Payment application, migration, or test source files were changed for this task.
- Branch remains `feature/tv3-backend`; no commit, push, merge, rebase, or PR was created.
- The existing uncommitted `SOA Project - 2026.md`, `docs/diagrams/Booking_erd.png`, and `docs/diagrams/Payment_erd.png` remain untouched.
