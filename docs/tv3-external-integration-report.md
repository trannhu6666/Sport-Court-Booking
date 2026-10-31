# TV3 External Integration Verification

Date: 2026-10-31
Branch: `feature/tv3-backend`

This report records configuration availability and automated verification only. Secret values, actual URLs, email addresses, and credentials are intentionally not included.

## Summary

| Area | Result | Notes |
| --- | --- | --- |
| VNPay configuration | **BLOCKED** | Payment `.env` is loaded, but TMN Code, Hash Secret, Return URL, and IPN URL are not configured. Payment URL is not the official Sandbox host. |
| VNPay signed/unit simulations | **PASS** | Payment automated tests pass, including URL/signature and simulated callback/idempotency coverage. These tests do not contact VNPay. |
| VNPay real Sandbox E2E | **BLOCKED** | No usable merchant credentials or callback URLs/public HTTPS endpoint are configured; no transaction was initiated. |
| Gmail SMTP configuration | **Configured, unverified** | SMTP host, port, username, App Password, sender, and STARTTLS are configured in Booking's local environment. Values are not disclosed. |
| Gmail mocked tests | **PASS** | Booking tests pass with SMTP mocked. No SMTP login or real email was attempted. |
| Gmail real send | **NOT RUN / BLOCKED** | No explicitly approved test recipient was supplied/configured for this run. |
| Booking/Payment regression | **PASS** | 30 Booking tests and 28 Payment tests pass. |

## Configuration inspection

Both service-local `.env` files exist and their Pydantic settings load configuration from the service-local paths. No configuration values were printed in the inspection output.

Payment configuration availability:

- `PAYMENT_DATABASE_URL`: present.
- Booking Service URL: present.
- Payment internal service token: missing.
- VNPay TMN Code and Hash Secret: missing.
- VNPay payment URL: configured value does not resolve to the official Sandbox host.
- VNPay Return URL and IPN URL: missing, so callback route matching and public HTTPS reachability cannot be verified.
- Frontend return URL: missing.

Booking configuration availability:

- Gmail SMTP host and port: present.
- SMTP username, App Password, and sender: present.
- STARTTLS: enabled.
- Court Service URL and Booking internal service token: missing; live Auth/Court-dependent integration remains unavailable.

`.env.example` contains placeholders/blank values and is not treated as a source of real credentials.

## VNPay verification

- **PASS — automated signed simulations:** Payment pytest passed. Existing tests exercise Sandbox URL construction, HMAC-SHA512 signing and validation, amount/reference checks, invalid callbacks, repeated IPN idempotency, payment success/failure handling, and durable outbox/Booking notification behavior using test fixtures.
- **BLOCKED — real Sandbox:** Required merchant credentials and callback endpoints are absent or not Sandbox-ready. The configured callback URLs cannot be matched against the implemented return/IPN routes, and no public HTTPS callback endpoint was verified.
- **NOT RUN — live transaction:** No Sandbox transaction was initiated. Simulated signed callbacks are not reported as VNPay E2E success.
- **BLOCKED — live Booking notification:** Payment's internal service token is missing; TV1/TV2 are also not available. The mocked tests do not establish live service-to-service integration.

## Gmail verification

- **PASS — mocked behavior:** Booking pytest passed, including tests for confirmation-email behavior, SMTP failure handling, and duplicate prevention. Tests use mocked SMTP; failed email does not roll back the booking confirmation.
- **BLOCKED — real Gmail SMTP:** Configuration fields are present, but no real SMTP authentication or send was attempted. There was no explicitly approved test recipient for this verification, so no email was sent. STARTTLS behavior and Gmail acceptance remain unverified against Gmail's servers.
- Confirmation email eligibility remains tied to a confirmed booking in the implementation; this run did not trigger a real confirmation email.

## Test results

| Check | Result | Output |
| --- | --- | --- |
| Booking pytest | **PASS** | 30 passed (40 deprecation warnings). |
| Payment pytest | **PASS** | 28 passed (2 deprecation warnings). |
| Booking `compileall` | **PASS** | `python -m compileall -q app tests` |
| Payment `compileall` | **PASS** | `python -m compileall -q app tests` |
| `git diff --check` | **PASS** | No whitespace errors. |
| VNPay Sandbox E2E | **BLOCKED** | Credentials and public callback configuration missing/not Sandbox-ready. |
| Real Gmail SMTP send | **NOT RUN** | No approved test recipient; no email sent. |

## Actions needed to unblock real verification

1. Configure the official VNPay Sandbox TMN Code and Hash Secret in `services/payment-service/.env`.
2. Set the official Sandbox payment URL and public HTTPS Return/IPN URLs that map to `/api/v1/payments/vnpay/return` and `/api/v1/payments/vnpay/ipn`.
3. Configure the Payment internal service token consistently with Booking, then ensure a test booking/payment path can run without Auth/Court production services (isolated test data/adapters only).
4. Provide an explicitly approved test recipient/booking address for Gmail verification; confirm the configured sender is authorized for that Gmail account. Then perform a controlled SMTP send.
5. Never copy `.env` contents into reports or commit local `.env` files.

## Changed files and Git status

Created: `docs/tv3-external-integration-report.md`.

No application code, database, Auth/Court files, or local `.env` files were changed. No commit, push, merge, or PR was made.

At report creation, the pre-existing untracked files were `SOA Project - 2026.md`, `docs/diagrams/Booking_erd.png`, `docs/diagrams/Payment_erd.png`, and `docs/tv3-mysql-test-report.md`; they were left untouched. The report itself is also untracked.
