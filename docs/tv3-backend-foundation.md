# TV3 Backend Foundation

Status: foundation only. Booking and payment lifecycle, QR creation/verification, email delivery, and cross-service calls are not implemented.

## Services and local run

Each service has its own `main.py`, `app` package, `requirements.txt`, and `.env.example`. From its service directory, install dependencies and run `uvicorn main:app --reload`. The `GET /health` endpoint checks that the ASGI application responds; it does not check database connectivity.

Set `BOOKING_DATABASE_URL` or `PAYMENT_DATABASE_URL` in the service environment. The SQLAlchemy engine is configured independently for each service. The SQL scripts under `database/booking/` are additive and create only TV3 databases/tables; they do not alter Auth or Court databases. The agreed database names are `soa_court_auth_db` (Auth, TV1), `soa_court_db` (Court, TV2), `soa_court_booking_db` (Booking, TV3), and `soa_court_payment_db` (Payment, TV3). This task changes only the TV3 names; TV1/TV2 should confirm and update their own configuration.

## Database inventory

Booking (`soa_court_booking_db`): `bookings`, `booking_qr_tokens`, `checkin_logs`, `email_logs` (4 tables). `bookings` has PK `id` and unique `booking_code`, `hold_id`. `booking_qr_tokens` has PK `id`, unique `booking_id` and `token_hash`, and an FK to `bookings`. `checkin_logs` has PK `id`, nullable FK `booking_id` to `bookings`. `email_logs` has PK `id` and required FK `booking_id` to `bookings`.

Payment (`soa_court_payment_db`): `payments`, `payment_attempts` (2 tables). `payments` has PK `id`, unique `payment_code`, `booking_id`, `idempotency_key`; `booking_id` is a logical cross-service reference and has no FK. `payment_attempts` has PK `id`, unique `idempotency_key`, unique `(payment_id, attempt_no)`, and FK `payment_id` to `payments`.

## Integration contracts to confirm

- TV1: JWT issuer, signing/verification keys or JWKS URL, accepted algorithms, subject/user ID format, role claim names and values, and ownership/admin authorization claims.
- TV2: slot detail and server-side price response, hold creation response/ID and expiry, hold confirmation and release APIs, timeout/error semantics, and venue ownership verification request/response.
- TV3 internal: payment creation and attempt payloads, booking context validation, payment result notification, duplicate-success response, and confirmation-pending retry/compensation behavior.

The repository currently has no documented API contracts for these calls. No Auth/Court integration is represented as complete.

## Proposal alignment

The proposal places Gmail confirmation under Payment after successful payment. The task's finalized rules assign confirmation email delivery to Booking after `CONFIRMED`; implementation should follow those finalized rules, with the discrepancy recorded here for report alignment.
