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

`POST /api/v1/bookings/{id}/qr` is available to the authenticated customer owning a `CONFIRMED` booking. It returns a one-time random `qr_payload` for the client to encode as a QR image; only its SHA-256 hash is stored, and reissue rotates the one active token. `POST /api/v1/owner/check-ins` takes `venue_id` and `qr_token`. It requires an authenticated Owner plus a successful Court ownership check, enforces `CONFIRMED`, venue match, unused token, and the interval from 30 minutes before start through booking end. A conditional update and row locks make token consumption single-use. `checkin_logs` records identifiable failures and successes without storing raw QR tokens.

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

Task 01 schemas stay intact. Task 02 adds `payment_notifications` by additive migration `database/booking/003_create_payment_notification_outbox.sql` (PK `id`, unique `payment_id`, FK to `payments`). Task 02.1 adds nullable gateway transaction metadata and a unique nullable transaction reference to `payment_attempts` via additive migration `database/booking/004_add_vnpay_attempt_fields.sql`. Task 03 adds nullable `customer_email` and `court_name` snapshots to `bookings` via additive migration `database/booking/005_add_customer_email_snapshot.sql`; the existing QR, check-in and email log tables are reused. Existing rows remain valid with nullable snapshots. SQLAlchemy maps BIGINT IDs as BIGINT on MySQL and INTEGER on SQLite for isolated tests.

## Integration status and open contracts

- **TV1 BLOCKED:** no Auth service JWT implementation or API/claim contract exists in this repository. HS256, numeric `sub`, role claim name and roles need TV1 approval; configure the actual shared verification key and role claim only after confirmation.
- **TV2 BLOCKED:** Court source contains no hold/confirm/release/slot/ownership contract. `CourtGateway` uses a provisional REST shape (`POST /internal/holds`, then `/internal/holds/{hold_id}/confirm|release`). Confirm request/response, price fields, hold expiry and error semantics with TV2. Never claim integration PASS from unit tests.
- **Owner list/check-in BLOCKED:** venue ownership verifier is intentionally fail-closed (503) until TV2 provides a contract. Tests use a fake verifier only; production QR check-in cannot bypass ownership verification.
- **TV1 email claim BLOCKED:** email uses only the signed JWT claim configured by `BOOKING_JWT_EMAIL_CLAIM`; TV1 must confirm that claim before Gmail delivery is enabled.
- **TV3 internal assumption:** Payment-to-Booking routes and shared token are implemented as documented provisional contract; set the same secret and base URL in both local environments.

Proposal/report differences: the proposal mentions Gmail confirmation after Payment success, while finalized business rules assign email to Booking only after `CONFIRMED`. Task 03 implements this timing. ERD/report should show `payment_notifications` and its outbox constraints. The existing Payment ERD image also omits the attempt-level `idempotency_key` and composite UNIQUE `(payment_id, attempt_no)` that exist in the agreed schema/model/SQL; update the source ERD/report separately.

Task 02.1 report update: the Payment ERD/report should also show `method` (`MOCK`/`VNPAY`), gateway transaction reference/number, response code, transaction status and gateway payment time on `payment_attempts`, including the unique gateway reference. Sandbox E2E remains unverified until real sandbox merchant credentials and publicly reachable callback URLs are configured; automated tests use signed local fixtures and do not represent a VNPay transaction.

Task 02.2/02.3/03 local verification: Booking and Payment settings resolve their respective service `.env` files independently of process working directory. Local MySQL contains four Booking tables and three Payment tables; additive migrations 004 and 005 were applied after schema preflight. Task 03 reused QR/check-in/email tables and added only nullable booking snapshots. Gmail delivery remains blocked until the JWT email claim, SMTP credentials and TV1/TV2 contracts are confirmed. Unit tests use fake adapters and do not establish integration PASS.

Task 03 ERD/report updates: keep the existing ERD PNG unchanged in this task. Update the editable ERD/report source to show nullable `bookings.customer_email` and `bookings.court_name`, plus the existing one-to-one `bookings` → `booking_qr_tokens` and one-to-many `checkin_logs`/`email_logs` relationships. Document hash-only QR storage, the `CHECKED_IN` state transition, email status and verified-JWT email source.

## Task 03.1 schema and report reconciliation

Booking's four live tables and Payment's three live tables were compared with their SQLAlchemy models by column set. MySQL metadata also confirms primary keys, nullability, unique constraints, Booking QR/check-in/email foreign keys, Payment attempt/outbox foreign keys, composite `(payment_id, attempt_no)` uniqueness, and the nullable unique VNPay transaction reference. Migrations 003 and 004 provide the Payment outbox and VNPay fields; migration 005 adds nullable `customer_email` and `court_name`. There are no cross-service foreign keys.

New editable ERD sources and PNG exports are available: [Booking ERD v2 source](diagrams/Booking_ERD_v2.dot), [Booking ERD v2 PNG](diagrams/Booking_ERD_v2.png), [Payment ERD v2 source](diagrams/Payment_ERD_v2.dot), and [Payment ERD v2 PNG](diagrams/Payment_ERD_v2.png). The original `Booking_erd.png` and `Payment_erd.png` files were preserved.

At the time of these historical notes, Auth/Court paths, JWT details, and venue ownership behavior were provisional. The current team baseline and inspected Auth/Court contracts are documented in [the integration reading guide](integration/README.md), [the Auth integration guide](integration/auth-integration-tv1-tv2-tv3.md), and the TV2 handover/source; verify the exact branch revision before integration. For the project report, use [API Contract v2](api-endpoints.md), the four database names above, `payment_notifications`, nullable Booking email/court snapshots, and VNPay attempt fields and constraints.

## Testing

`pytest` suites use isolated temporary SQLite databases and test-only fake adapters/identity overrides. They do not write or delete rows in local MySQL. MySQL `SELECT FOR UPDATE` concurrency behavior and real TV1/TV2 calls remain unverified pending integration setup.
