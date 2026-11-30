# TV3 Booking and Payment Core

> **Historical implementation notes — not the current integration contract.** This document records an earlier TV3 implementation state. Its port assignments, provisional JWT assumptions, `hold_id` Court API description, and ownership-integration blockers have been superseded by current source and team references. Use [the API endpoint reference](api-endpoints.md), [the TV2–TV3 Customer handoff](integration/customer-court-selection-tv2-tv3.md), [the shared integration guide](integration/README.md), and the TV2 `team_integration_notice.md` on `feature/tv2-backend` for current contracts. Dated test and schema observations below remain historical evidence only; verify them again before relying on them.

> **Current team baseline:** four microservices with four independent databases (Auth, Court, Booking, Payment). The team has also confirmed that TV3 owns the Owner QR webcam/scanner UI and its QR/check-in flow. Older three-database/module wording and any pre-decision scanner notes below are historical only; see the maintained [team ownership guide](integration/team-ui-ownership.md).

Status: Task 03 adds Booking QR check-in and confirmation email on top of the Task 02 core. Each microservice owns an independent MySQL database:

| Service | Owner | Database |
|---|---|---|
| Auth | TV1 | `soa_court_auth_db` |
| Court | TV2 | `soa_court_db` |
| Booking | TV3 | `soa_court_booking_db` |
| Payment | TV3 | `soa_court_payment_db` |

The TV1/TV2 names are recorded for team alignment only; this change does not alter their configuration or databases.

## Running services

Each service resolves its `.env` relative to its own module, so it can be started from the repository root or its service directory:

```powershell
cd services/booking-service
uvicorn main:app --reload --port 8001
```

```powershell
cd services/payment-service
uvicorn main:app --reload --port 8002
```

Do not commit `.env`. Configure the environment variables documented in each `.env.example`. Both services require an approved TV1 JWT HMAC secret and a shared internal-service token before protected operations can work. The current adapters accept HS256 JWTs with numeric `sub`, `exp`, and a configurable role claim (default `role`, values `CUSTOMER`, `OWNER`, `ADMIN`). This is an explicit provisional contract assumption, not verified integration with TV1.

## Booking behavior

Booking creation accepts `slot_id` only. It gets identity from a verified bearer token and obtains venue/court/time/price/hold information from `CourtGateway`. Hold expiry is capped at ten minutes. If TV2 configuration is missing, the operation returns 503; no fake hold is used in production. The SQLAlchemy unique `hold_id` constraint and active booking check prevent duplicates.

Expired pending bookings are marked `EXPIRED` when accessed via the payment-context/history/detail path; Court hold release is attempted. Payment failure leaves a live hold booking pending. Payment success commits `CONFIRMATION_PENDING` before Court confirmation; a failed Court call leaves that state for retry. Repeated trusted Payment callbacks retry Court confirmation. Cancellation is allowed only to the customer, within 30 minutes of payment and before start/check-in; it does not refund.

## QR check-in and confirmation email

`POST /api/v1/bookings/{id}/qr` is available to the authenticated customer owning a paid `CONFIRMED` booking. It returns a one-time random `qr_payload` for the client to encode as a QR image; only its SHA-256 hash is stored, and reissue rotates the one active token. `POST /api/v1/owner/check-ins` takes `venue_id` and `qr_token`. It requires an authenticated Owner plus a successful Court ownership check, enforces paid `CONFIRMED` state, venue match, unused token, and in normal mode the window from 30 minutes before the first reserved slot until that slot ends. A conditional update and row locks make token consumption single-use. `BOOKING_DEMO_CHECKIN_MODE` defaults to false and bypasses only the time window. `checkin_logs` records identifiable failures and successes without storing raw QR tokens.

When a trusted Payment callback and Court confirmation move a booking to `CONFIRMED`, Booking sends a confirmation through configured SMTP and records `SUCCESS`/`FAILED` in `email_logs`. `CONFIRMATION_PENDING` never sends mail. A `PENDING` log guards concurrent duplicate sends; successful logs are not resent, while a failed send can retry on a repeated trusted confirmation callback. Booking state is committed before SMTP and is not rolled back on mail failure. Customer email comes only from the configured claim in a signature-verified JWT, then is snapshotted on the booking; absent email or SMTP configuration results in a failed log without sending. Court name is included when the hold response supplies it; otherwise the email uses the court ID.

Configure `BOOKING_JWT_EMAIL_CLAIM` to the claim agreed with TV1. Gmail SMTP values belong in the untracked Booking `.env`: `BOOKING_SMTP_HOST`, `BOOKING_SMTP_PORT`, `BOOKING_SMTP_USERNAME`, `BOOKING_SMTP_APP_PASSWORD`, `BOOKING_SMTP_FROM`, and `BOOKING_SMTP_STARTTLS`. `.env.example` contains only placeholders. Unit tests replace SMTP and ownership with fakes; they do not send email or establish TV1/TV2 integration.

## Payment behavior

Payment initiation retrieves authoritative amount/customer/status from Booking Service's protected payment-context endpoint. Frontend-supplied amount is not accepted. A unique booking constraint allows one Payment record per booking. Initiation and attempt idempotency keys are independent. MySQL transactions and `SELECT ... FOR UPDATE` serialize attempts; unique constraints handle duplicate races.

For successful attempts, the payment, attempt and `payment_notifications` outbox row commit before the Booking callback. When Booking is unavailable or Court remains `CONFIRMATION_PENDING`, the durable outbox remains `PENDING`. A trusted internal caller can retry with `POST /internal/payments/{id}/notify-booking`; success is then recorded as `SENT`.

Payment methods are `MOCK` and `VNPAY`. MOCK continues to use `/simulate`. VNPAY uses PAY API 2.1.0 with HMAC-SHA512 and requires the five `VNPAY_*` settings shown in the Payment `.env.example`; no sandbox credentials are included in the repository. `create-url` creates one unique gateway transaction reference per attempt. A pending attempt blocks another attempt; a signed failed IPN allows a new attempt only if the Booking hold and amount remain valid. The browser Return endpoint verifies and displays state only. A signed IPN is the only callback that can update the payment. Both `vnp_ResponseCode` and `vnp_TransactionStatus` must be `00` for success. Payment success and its outbox record are committed before notifying Booking. See the [official VNPay PAY API documentation](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html).

## API endpoints

Customer, Owner and Admin routes require `Authorization: Bearer <JWT>`. Internal routes require `X-Internal-Token`. See [api-endpoints.md](api-endpoints.md) for endpoint details and examples.

`api-endpoints.md` is the TV3 API Contract v2 and records the current HTTP method/path, request, response, access and status behavior. QR issuance is `POST /api/v1/bookings/{booking_id}/qr` and QR consumption/check-in is `POST /api/v1/owner/check-ins`; these differ from the initial proposal's `GET .../qr` and `/api/v1/checkins/verify`. The proposal's route names are not aliases implemented by the current services.

## Database changes

Task 01 schemas stay intact. Payment database initialization is maintained under `database/payment/`: `001_create_payment_schema.sql` creates the Payment schema, `002_create_payment_notification_outbox.sql` adds `payment_notifications` (PK `id`, unique `payment_id`, FK to `payments`), and `003_add_vnpay_attempt_fields.sql` adds nullable gateway transaction metadata and a unique nullable transaction reference to `payment_attempts`. The equivalent SQL files previously kept under `database/booking/` were historical copies and have been removed; they are not part of Booking initialization. Payment Service connects to `payment-db`. Task 03 adds nullable `customer_email` and `court_name` snapshots to `bookings` via additive migration `database/booking/005_add_customer_email_snapshot.sql`; the existing QR, check-in and email log tables are reused. Existing rows remain valid with nullable snapshots. SQLAlchemy maps BIGINT IDs as BIGINT on MySQL and INTEGER on SQLite for isolated tests.

### Current Booking schema after HOLD-session migration

The Booking ORM currently defines seven Booking-owned tables: `bookings`, `booking_slots`, `booking_qr_tokens`, `checkin_logs`, `email_logs`, `owner_booking_notifications`, and `owner_booking_issues`. `booking_slots` stores one child row per selected slot, including the Court slot ID, venue/court IDs, HCMC local slot date, UTC-normalized naive `start_time`/`end_time` values, Court-derived prices, and slot state; it references only the local `bookings` table. The overdue notification table has one unique notification type per booking and stores the responsible Court-resolved Owner ID. `owner_booking_issues` records an Owner issue report without changing booking status. Court and Payment IDs remain cross-service identifiers, with no cross-service foreign keys.

Booking Service now starts a lightweight 60-second in-process overdue scan. Paid `CONFIRMED`/`CHECKED_IN` bookings remain unchanged after their scheduled end; after the final reserved slot plus 15 minutes, the worker writes one `AWAITING_COMPLETION` in-app Owner notification. An Owner can complete only a checked-in booking or record an issue. The current booking lifecycle has no `NO_SHOW` status; `NO_SHOW` is recorded only as an issue type. The worker uses a Court internal owner lookup and fails/retries on a later pass if Court cannot resolve the owner. The migration adding both tables is `database/booking/008_add_owner_booking_attention.sql`; it must be applied through the reviewed migration process before deploying this code.

`database/booking/006_add_booking_hold_sessions.sql` targets `soa_court_booking_db`. It adds nullable `hold_session_id`, `hold_session_status`, and `create_idempotency_key` columns to `bookings`, plus nullable unique indexes on the two identifiers, and creates `booking_slots` with a unique `(booking_id, slot_id)` constraint, a local FK to `bookings`, and booking/slot indexes. The legacy `bookings.slot_id` and other booking columns remain; old single-slot rows can still be read through `slot_id`. Migration 006 does not backfill `booking_slots` for existing rows, so legacy rows may have an empty child-slot collection and continue through the legacy single-slot path.

Migration 006 is not idempotent: its `ALTER TABLE` adds columns and indexes without existence guards, and it creates `booking_slots` without `IF NOT EXISTS`. Do not blindly rerun it or treat it as an automatic upgrade. Compose's `booking-db` uses MySQL 8.0, mounts `./database/booking` at `/docker-entrypoint-initdb.d`, and uses the named `booking_db_data` volume. The SQL initialization scripts run in filename order only when MySQL initializes a fresh data directory; restarting or recreating a container while retaining that volume does not apply newly mounted SQL files. Booking's `main.py` registers the API router and starts the in-process overdue-notification scan; no automatic migration runner is present. An existing database therefore needs a deliberately reviewed, backed-up migration procedure with schema preflight and a single controlled application of migration 006, plus migration 008 before deploying the overdue feature. No database was inspected or changed for this documentation update.

## Integration status and open contracts

- **Historical TV1 blocker (superseded):** this audit predates the integrated Auth service. Current Auth routes and JWT claims are documented in `docs/integration/auth-integration-tv1-tv2-tv3.md`; Booking validates the configured signature, issuer, numeric `sub`, role, and reads a valid optional email claim. Current deployment secrets and runtime health still require environment-specific verification.
- **Historical TV2 blocker (superseded):** this earlier audit preceded the Court internal HOLD-session and ownership APIs now documented in `docs/api-endpoints.md`. Its provisional `/internal/holds` paths are not the current contract. Current unit tests and prior local integration records are not evidence of a live deployment being healthy now.
- **Historical Owner list/check-in blocker (superseded):** the earlier implementation failed closed while ownership verification was pending. Current source calls Court's internal ownership endpoint; production access remains fail-closed if Court is unavailable or the response cannot be verified.
- **Historical email-claim dependency (superseded by inspected source):** Auth issues an `email` JWT claim; Booking defaults its optional email-claim setting to `email`, validates the claim before using it as a booking snapshot, and does not require it for authorization. SMTP delivery still depends on valid mail configuration and is not established by this source review.
- **TV3 internal integration:** Payment-to-Booking routes use the shared `X-Internal-Token` contract documented in [API Contract v2](api-endpoints.md). The shared token proves possession, not unique service identity; runtime configuration must be checked without exposing its value.

Proposal/report differences: the proposal mentions Gmail confirmation after Payment success, while finalized business rules assign email to Booking only after `CONFIRMED`. Task 03 implements this timing. ERD/report should show `payment_notifications` and its outbox constraints. The existing Payment ERD image also omits the attempt-level `idempotency_key` and composite UNIQUE `(payment_id, attempt_no)` that exist in the agreed schema/model/SQL; update the source ERD/report separately.

Task 02.1 report update: the Payment ERD/report should also show `method` (`MOCK`/`VNPAY`), gateway transaction reference/number, response code, transaction status and gateway payment time on `payment_attempts`, including the unique gateway reference. Sandbox E2E remains unverified until real sandbox merchant credentials and publicly reachable callback URLs are configured; automated tests use signed local fixtures and do not represent a VNPay transaction.

Historical Task 02.2/02.3/03 note (before HOLD-session migration 006): the local MySQL observation recorded four Booking tables and three Payment tables and noted that additive migrations 004 and 005 had been applied after schema preflight. That observed count predates `booking_slots`; the current ORM defines seven Booking-owned tables. The historical observation was not re-checked against MySQL for the present documentation update, so it does not establish whether migrations 006 or 008 are applied to any current database. The earlier Gmail and integration limitations remain historical observations and must be re-verified against current configuration before being used as deployment status.

Historical Task 03 ERD/report note: that earlier task requested updates to editable ERD/report sources for nullable Booking snapshots and QR/check-in/email relationships. It is retained as project history; it is not a statement that those edits remain outstanding.

## Historical Task 03.1 schema and report reconciliation (before migration 006)

The prior audit compared four then-existing Booking tables and three Payment tables with their SQLAlchemy models and recorded MySQL metadata checks at that time. It predates `booking_slots` and migration 006; it is not evidence that the current seven-table Booking schema or migrations 006/008 have been applied to any existing database. Migrations 003 and 004 mentioned in that historical report refer to earlier Payment migration numbering; the current canonical Payment initialization files are under `database/payment/` as listed above. There are no cross-service foreign keys in the current Booking models/migrations.

New editable ERD sources and PNG exports are available: [Booking ERD v2 source](diagrams/Booking_ERD_v2.dot), [Booking ERD v2 PNG](diagrams/Booking_ERD_v2.png), [Payment ERD v2 source](diagrams/Payment_ERD_v2.dot), and [Payment ERD v2 PNG](diagrams/Payment_ERD_v2.png). The original `Booking_erd.png` and `Payment_erd.png` files were preserved.

At the time of these historical notes, Auth/Court paths, JWT details, and venue ownership behavior were provisional. The current team baseline and inspected Auth/Court contracts are documented in [the integration reading guide](integration/README.md), [the Auth integration guide](integration/auth-integration-tv1-tv2-tv3.md), and [API Contract v2](api-endpoints.md); verify the exact branch revision before integration. For the project report, use the four database names above, `payment_notifications`, nullable Booking email/court snapshots, and VNPay attempt fields and constraints.

## Testing

`pytest` suites use isolated temporary SQLite databases and test-only fake adapters/identity overrides. They do not write or delete rows in local MySQL. MySQL `SELECT FOR UPDATE` concurrency behavior and real TV1/TV2 calls remain unverified pending integration setup.
