# Sport Court Booking System — Comprehensive Project Report

**Project:** Service-Oriented Architecture final project

**Repository branch reviewed:** `integration`

**Implementation baseline:** `4a11610` plus the current uncommitted final-improvement work

**Report date:** 30 November 2026
**Course template:** `SOA Project - 2026.pdf` in the repository root. The pasted task named a `docs/` path, but that path does not exist; the root PDF was inspected and preserved.

> This report reflects the source code, SQL schemas, Compose configuration, frontend, tests, and runtime evidence inspected for this work. A listed endpoint or page is not by itself proof of a successful end-to-end workflow. Test and provider limitations are stated explicitly.

## Contents

1. Introduction
2. Requirements and business workflows
3. System architecture
4. Database design
5. Use-case analysis
6. Core mechanisms and constraints
7. User interface
8. Testing and evaluation
9. Strengths, limitations, and future work
10. Conclusion
11. References and appendices

## Chapter 1 — Introduction

### 1.1 Project overview

Sport Court Booking is a web application for discovering sports facilities, reserving time slots, processing payments, and operating venues. The project uses a shared browser frontend for Customer, Owner, and Admin roles, with four FastAPI services behind an Nginx Gateway.

### 1.2 Problem statement

Manual court reservation often relies on calls or chat messages, making availability, payment, ownership, and check-in difficult to coordinate. The system models these activities through service APIs and independent service databases.

### 1.3 Objectives and scope

The implementation covers account authentication and roles, sports/venue/court catalogues, schedules and availability, multi-slot booking with temporary HOLD, MOCK/VNPay payment paths, booking history and cancellation, QR check-in, Owner operations, Admin monitoring, and optional email/media integrations.

The system is a course/local-development application. Real provider availability depends on credentials and permissions; it is not represented as a production payment or identity platform.

### 1.4 Stakeholders

| Actor | Main responsibilities |
| --- | --- |
| Customer | Find courts, reserve slots, pay, review/cancel eligible bookings, present booking QR |
| Owner | Manage owned facilities and schedules, review bookings/revenue, check in Customers, create walk-ins |
| Admin | Manage users and shared catalogue data, inspect bookings/payments/check-ins |
| External providers | Google credential verification, email transport, VNPay payment callbacks, Cloudinary media hosting |

### 1.5 Report organization

The report follows the course template’s chapter-oriented organization: introduction, requirements/use cases, architecture, database design, core mechanisms, UI, evaluation, limitations, and conclusion.

## Chapter 2 — Requirements and business workflows

### 2.1 Functional requirements

| Area | Implemented behavior evidenced in source |
| --- | --- |
| Authentication | Registration, password login, profile operations, JWT role claims, optional Google Identity Services credential verification |
| Court discovery | Public active sports, venues, courts and time slots; inactive catalogue records are excluded from public booking selection |
| Booking | Authenticated Customer creates one Booking for one or more slots on the same court and local date; Court is authoritative for hold and prices |
| Payment | Payment is unique per Booking; idempotent payment creation and MOCK simulation; optional VNPay signed URL/return/IPN processing |
| Cancellation | Booking validates ownership/state; confirmed session cancellation calls Court’s dedicated confirmed-session operation; no automatic refund is issued |
| Owner operations | Ownership-scoped venue/court/schedule, booking, walk-in, check-in, revenue, issue and completion workflows supported by API/UI |
| Admin operations | User/Owner controls and sports/venue/court catalogue operations; booking/payment/check-in monitoring where endpoints exist |
| Notifications | Booking email log and Payment-to-Booking notification/outbox records; Mailpit is the default local SMTP target |

### 2.2 Important business constraints

- A multi-slot selection uses one Court HOLD session. Requested slots must be for one court and one Asia/Ho_Chi_Minh local date; slots need not be consecutive.
- HOLD expiry is a UTC instant, ten minutes from the start of the session. Adding slots does not extend it.
- Court returns authoritative slot snapshots and prices. The frontend does not set the Customer identity or authoritative amount.
- A checkout claim freezes slot changes. Expired or cancelled sessions cannot be revived by a late confirm request.
- Payment amount is verified against Booking payment context. Payment and Booking are separate services and do not share a database transaction.
- A QR is associated with the Booking, not each individual slot. Check-in is state-, payment-, ownership-, validity-, and one-time-use constrained.
- Offline walk-in payment is recorded only through the supported Owner workflow and its payment confirmation input; it must not be treated as an online Customer payment.
- Deactivation is a status change, not deletion of historical business data.

### 2.3 Non-functional requirements

The project uses API versioning (`/api/v1`), JWT authorization, service-specific database ownership, internal-token protection for internal APIs, request idempotency for selected mutations, bounded HTTP timeouts, input validation, and health checks. Availability and correctness rely on transactional database logic within each owning service; there is no distributed transaction across services.

## Chapter 3 — System architecture

### 3.1 Components

1. **Nginx Gateway** serves static HTML/CSS/JavaScript and proxies public API routes to Auth, Court, Booking, and Payment. Internal-only route prefixes are rejected by the public Gateway configuration.
2. **Auth Service** owns users, password hashing, JWT issuance, profile and role controls, and optional Google credential verification.
3. **Court Service** owns sports, venues, courts, court media metadata, time slots, HOLD sessions, session-slot membership snapshots, HOLD idempotency records, and reviews.
4. **Booking Service** owns bookings, booking slot snapshots, QR tokens, check-in logs, email logs, Owner notifications, and Owner issue records.
5. **Payment Service** owns payment records, attempts, and the durable notification record used to notify Booking.
6. **MySQL 8.0** runs as four separate databases with separate named volumes. Service IDs crossing database boundaries are logical references, not cross-database foreign keys.
7. **Mailpit** is the default local SMTP capture service. Gmail SMTP, Google Login, VNPay Sandbox, and Cloudinary are optional.

### 3.2 Communication

Browsers call the Gateway with a JWT for protected operations. Booking calls Court’s internal HOLD/ownership APIs. Payment calls Booking’s internal payment-result endpoint. Court may query Auth’s internal user-role API for Admin Owner assignment. No service directly reads or writes another service’s database.

The shared `INTERNAL_TOKEN` proves possession of the configured secret; it does not cryptographically identify which service is calling. Internal network placement and route controls reduce exposure, but the token is not a distinct per-service identity credential.

### 3.3 Architecture diagram

**Figure 1. Microservice architecture and service-owned databases.**

![Microservice architecture](diagrams/Microservice_Architecture.png)

Editable source: [`Microservice_Architecture.dot`](diagrams/Microservice_Architecture.dot).

### 3.4 Runtime configuration

Compose defines Auth, Court, Booking, Payment, four MySQL services, Nginx Gateway, Mailpit, and one-shot migration/demo-seed services. Default published application ports are Auth 8001, Court 8002, Booking 8003, Payment 8004, Gateway 8080, and Mailpit UI 8025. Optional secrets are read from the ignored root `.env`; `.env.example` contains placeholders/defaults, not live credentials.

## Chapter 4 — Database design

### 4.1 Database ownership

| Database | ORM/schema tables | Main relationships |
| --- | ---: | --- |
| Auth | 1 (`users`) | User has role/status; other databases store logical user IDs |
| Court | 9 | Physical venue/court/sport/slot and HOLD-session membership/operation relationships |
| Booking | 7 | Booking owns slot snapshots, QR, check-in, email, Owner notification and issue records |
| Payment | 3 | Payment owns attempts and one notification/outbox record |

The counts come from the current models and Auth schema: Court’s `sports_categories`, `venues`, `courts`, `court_media`, `time_slots`, `hold_sessions`, `hold_session_slots`, `hold_operations`, `court_reviews`; Booking’s `bookings`, `booking_slots`, `booking_qr_tokens`, `checkin_logs`, `email_logs`, `owner_booking_notifications`, `owner_booking_issues`; Payment’s `payments`, `payment_attempts`, `payment_notifications`.

### 4.2 Physical versus logical relationships

Solid relationships in the service ERDs are database foreign keys inside that service database. For example, `booking_slots.booking_id` references `bookings.id`, while `payments.booking_id` is unique but has no physical Booking-database foreign key. `venues.owner_id`, `bookings.customer_id`, `bookings.court_id`, Court slot IDs stored in Booking, and Payment’s `booking_id` are logical cross-service references.

### 4.3 Service ERDs

#### Auth database

**Figure 2. Auth database physical ERD.**

![Auth ERD](diagrams/Auth_ERD.png)

#### Court database

**Figure 3. Court database physical ERD.**

![Court ERD](diagrams/Court_ERD.png)

#### Booking database

**Figure 4. Booking database physical ERD.**

![Booking ERD](diagrams/Booking_erd.png)

Editable source: [`Booking_ERD.dot`](diagrams/Booking_ERD.dot).

`booking_slots` stores each selected Court slot and its Court-derived date/time/price snapshot. Legacy `bookings.slot_id` remains for compatibility; older records are not automatically backfilled into `booking_slots` by the HOLD-session migration.

#### Payment database

**Figure 5. Payment database physical ERD.**

![Payment ERD](diagrams/Payment_erd.png)

Editable source: [`Payment_ERD.dot`](diagrams/Payment_ERD.dot).

#### Consolidated logical ERD

**Figure 6. Consolidated business ERD with physical and logical relationships distinguished.**

![Consolidated ERD](diagrams/Consolidated_Logical_ERD.png)

Dashed relationships are logical references across separately owned databases; they are not MySQL foreign keys.

### 4.4 Initialization and migrations

Compose mounts SQL under `database/` into the migration runner. The runner stores a version, checksum, and state in each database’s `schema_migrations` table; an already-applied unchanged migration is skipped. A changed checksum or a migration left in `APPLYING` requires manual review. MySQL DDL can implicitly commit, so an interrupted migration must not be blindly replayed. Docker’s standard MySQL initialization mount behavior is separate from the project’s explicit Compose migration runner.

## Chapter 5 — Use-case analysis

### 5.1 Actors and principal use cases

- **Customer:** authenticate, browse, inspect availability, create/manage booking, pay, view booking history/QR, cancel eligible booking.
- **Owner:** authenticate, manage owned venues/courts and schedules, view bookings/revenue, create walk-in booking, scan/check in, complete eligible booking.
- **Admin:** authenticate, manage user/Owner accounts and sports/venue/court catalogue, monitor system bookings, payments, check-ins, and supported reports.

**Figure 7. Overall use-case diagram.**

![Overall use-case diagram](diagrams/Overall_Use_Case.png)

Editable source: [`Overall_Use_Case.dot`](diagrams/Overall_Use_Case.dot).

### 5.2 Example Customer booking use case

**Preconditions:** Customer is authenticated; requested courts are active; slot date is not in the past; chosen slots are available.

**Main flow:** Customer selects one or more slots for a single court/date; frontend sends slot IDs; Booking obtains Customer identity from JWT principal; Booking asks Court to create a HOLD session; Court checks and holds the complete batch atomically and returns a priced snapshot; Booking persists the booking and child rows; Customer claims checkout and selects payment.

**Alternatives:** Invalid/unavailable slots yield an error; if Booking persistence fails after Court HOLD, Booking attempts release compensation and reports unresolved compensation rather than claiming success; expired holds are released by Court’s expiry worker/fallback.

**Postcondition:** A valid pending Booking references the Court HOLD session or the request fails without reporting a partial success.

### 5.3 Example Owner check-in use case

Owner supplies a QR token through the management UI. Booking verifies token and booking/payment eligibility, time-window policy (unless Demo Check-in Mode bypasses only that check), Owner-to-venue ownership, and one-time use. A successful check-in moves the Booking into the check-in lifecycle; completion is available only in supported eligible states.

### 5.4 Other implemented use cases

- **Register, sign in, and manage profile — Customer/Owner/Admin.** Public registration creates a Customer; sign-in verifies credentials and returns a JWT. Protected profile actions use the authenticated principal. Inactive accounts and invalid credentials are rejected; Admin account-management routes enforce the Admin role.
- **Browse and inspect availability — Customer.** The Customer selects an active sport, venue, court, and date, then views available slots. Inactive catalogue records and unavailable slots are excluded or rejected by the APIs. A failed availability request remains an error, not a fabricated empty success.
- **Pay for a booking — Customer.** The Customer claims checkout and creates a Payment for the Booking’s server-owned amount. MOCK uses an authenticated API simulation; VNPay uses a signed redirect and server callback/IPN. Only a verified success callback confirms the Booking. Pending or failed results do not become frontend-only success.
- **Cancel a booking — Customer.** Booking checks ownership and cancellation eligibility. For a confirmed multi-slot Booking, it asks Court to atomically cancel the confirmed HOLD session before persisting `CANCELLED`; previously released memberships remain released. No automatic refund is issued. Eligible legacy single-slot records retain their existing path.
- **Manage the sport/venue/court catalogue — Admin/Owner.** Admin manages system sports and catalogue records under Admin routes; Owners manage only venues and courts within their verified ownership. Create/edit/deactivate/reactivate operations are API-backed; deactivation preserves historical booking/payment records.
- **Manage schedules and slots — Owner.** An authenticated Owner views schedules and slot states for owned venues/courts and invokes supported schedule operations. The service validates ownership and slot business rules; client-submitted IDs alone do not grant access.
- **Create a walk-in booking — Owner.** The Owner selects an owned venue/court and available slots, provides guest contact details, and records an available offline payment method only after receipt is confirmed. Booking does not create a Customer account for the guest; the payment remains subject to Payment Service records and eligibility.
- **Review booking/payment revenue — Owner/Admin.** The authorized management user requests scoped or system-level reports. Revenue uses successful Payment records and `paid_at`; pending/failed/refunded entries are not treated as collected revenue. Supported CSV exports follow the active report filters.
- **Send booking notifications — Booking Service.** After the relevant booking transition, Booking attempts customer email and records the outcome in `email_logs`; owner notifications are persisted separately. SMTP failure is recorded and does not reverse a successful Payment. A general durable email retry worker is not established by current source.

## Chapter 6 — Core mechanisms and constraints

### 6.1 Authentication and authorization

Auth stores PBKDF2 password hashes and issues signed JWTs. The browser shared adapter stores the session and sends `Authorization: Bearer …` to protected Gateway APIs. Backend dependencies validate role and principal. Owner routes filter/validate records by the authenticated Owner; a supplied resource identifier is not sufficient proof of ownership. Demo roles are seeded for local development only.

### 6.2 HOLD and Booking consistency

Court owns availability and slot price. The HOLD implementation uses a session row, slot rows, deterministic locking, membership snapshots, unique active-slot fencing, idempotency operation records, and a background expiry worker. Booking stores a separate snapshot and calls Court for changes. The services do not share a transaction. A booking-creation compensation failure can therefore leave a Court hold requiring retry/reconciliation; logs and API failures must not imply the release succeeded without a verified Court response.

### 6.3 Booking lifecycle and cancellation

Booking status is owned by Booking Service. Payment confirmation is delivered to Booking through an internal callback. Confirmed multi-slot cancellation uses Court’s dedicated `cancel-confirmed` operation so Court atomically releases confirmed memberships while preserving previously released memberships. Booking becomes `CANCELLED` only after Court confirms cancellation. No automatic refund is implemented. Legacy single-slot behavior remains supported where session fields are absent.

### 6.4 Payment and callbacks

Payment creates an idempotent record for the Booking and checks the current payment context/amount. MOCK simulation is a protected API call, not a frontend-only success. VNPay URLs use configured merchant settings and a signature; Return and IPN handlers validate the signature. IPN/callback handling and Payment-to-Booking notification are idempotent within the implemented records. A success callback is not equivalent to a real provider transaction unless signed provider callbacks have been observed in a Sandbox test.

The current MOCK endpoint is part of the application API and is suitable for a local demonstration; configuration and deployment policy should prevent exposing it as an unrestricted production payment path.

### 6.5 QR and Demo Check-in Mode

Booking stores a hash of the QR token and tracks its use. QR validation is scoped to a booking; the Customer sees the booking QR after confirmation. Demo Check-in Mode is a Booking Service environment setting, default `false`; it bypasses only the configured time window and retains payment/state/token/ownership/one-time checks.

### 6.6 Email and media

Booking’s default SMTP host is `mailpit`; message capture is local and should not be reported as Gmail delivery. Booking stores email send outcomes in `email_logs`; current evidence does not establish a durable automatic email retry worker. Court uploads Venue images and Court media to Cloudinary when configured and persists the returned secure URL. Runtime testing recorded provider HTTP 502 because the configured Cloudinary account/key lacked upload/create permission. The route returns an error rather than a fake success.

### 6.7 Errors and data boundaries

Gateway routes public service APIs and denies internal prefixes. Services map upstream errors, use request timeouts, and avoid revealing internal secrets. There is no distributed transaction across Auth/Court/Booking/Payment. The shared internal token is a shared-secret check rather than unique service identity.

## Chapter 7 — User interface

### 7.1 Customer interface

Customer pages include welcome/sign-in, court search and detail, multi-slot selection, checkout/payment, booking history/detail, booking QR, and check-in success. The checkout displays booking and Court-derived price information and connects to payment endpoints. Existing screenshot evidence is under `test-evidence/screenshots/` and comes from the project’s recorded UI preview/testing artifacts; it is not presented as a new live browser session.

### 7.2 Management interface

The shared Management UI has role-dependent Owner/Admin navigation. Catalogue tabs cover sports, venues, and courts; Owner edits are ownership-scoped; Admin has broader catalogue/user oversight. Other pages include schedules, bookings, walk-ins, QR check-in, and revenue reports. API-backed pages use the shared API client; preview mode is explicitly labeled and uses sample data only in preview.

### 7.3 UI test limits

The current environment has no Playwright/Puppeteer package or configured browser automation runner. Existing Node frontend tests verify API integration, route calls, state handling, and markup contracts, but do not prove pixel-level browser layout, real camera behavior, or a live authenticated E2E session.

## Chapter 8 — Testing and evaluation

### 8.1 Test approach

The project contains Auth, Court, Booking, and Payment service tests plus Node frontend tests. Backend tests use isolated SQLite fixtures and mocks where designed; these do not prove MySQL locking/concurrency or live external provider behavior. Compose health checks provide runtime liveness/readiness evidence for the configured local stack.

### 8.2 Evidence recorded for this improvement work

| Check | Result | Scope / limitation |
| --- | --- | --- |
| Frontend Node tests | 32 passed, 0 failed | `node --test frontend/tests/*.test.js`; customer auth, management API/media, owner booking, and revenue flows |
| Auth service suite | 20 passed | Disposable test container; Auth unit/API tests, including demo seed hash verification |
| Court service suite | 78 passed | Disposable test container; includes Sport CRUD/deactivation regression tests; not MySQL concurrency testing |
| Booking service suite | 154 passed | Disposable test container; SQLite fixtures/mocks as defined by the suite |
| Payment service suite | 54 passed | Disposable test container; unit/API tests and mocked Booking integration |
| Demo seed idempotency | Pass; no count changes on second run | Existing Auth/Court/Booking/Payment records preserved; seed reported zero new accounts, venues, courts, or slots on rerun |
| Demo Auth login/profile | 6 of 6 passed with expected roles | Auth API login and `/api/v1/users/me`; credentials/tokens were not recorded in logs |
| Bash syntax and Setup menu | Passed | Git Bash 5.2.37; `bash -n` passed for both scripts and TTY runs exercised startup, status, logs, restart, stop, start, check-in mode toggle, and exit behavior |
| PowerShell Setup helper | Passed | PowerShell parser validation and interactive Demo Check-in Mode enable/disable flow; Booking Service was recreated for each change |
| Docker Compose config | Passed | `docker compose config --quiet`; no fresh-volume destructive test was performed |
| Nginx configuration | Passed | `docker compose exec -T nginx-gateway nginx -t` against the running Gateway container |
| Compose runtime | 10 long-running services healthy; migration and seed jobs exited 0 | Setup Start brought databases, four APIs, Gateway, and Mailpit online; the two one-shot dependency jobs completed successfully |
| Login page routes | HTTP GET 200 for Customer and Management entry pages | Read-only Gateway requests; not a browser-rendering test |
| MOCK live flow | Prior evidence: two successful mock payments and Booking notifications | Existing records retained; not a VNPay transaction |
| Cloudinary live upload | Failed at provider with HTTP 502 | API key/account lacked create/upload permission; no successful asset upload was confirmed |
| VNPay signed callback/transaction | Not tested | Unsigned route probes were rejected as expected in prior verification; no Sandbox payment was performed |
| Browser visual/E2E | Not run | No Playwright/Puppeteer package or configured browser automation runner available |

The sequential seed rerun created zero new accounts, venues, courts, and slots. Read-only aggregate counts before and after were unchanged: Auth had 6 users (1 Admin, 2 Owners, 3 Customers); Court had 4 venues, 9 courts, and 2,133 slots (Owner ID 3: 2 venues/5 courts/1,185 slots; Owner ID 4: 2 venues/4 courts/948 slots); Booking had 7 bookings and 9 `booking_slots`; Payment had 4 `PENDING` and 3 `SUCCESS` records. The six documented demo accounts authenticated through Auth and returned the expected role/profile. These are local-environment counts, not portable seed guarantees.

### 8.3 Interpreting results

Automated unit/API tests, mocked service tests, runtime health checks, browser UI tests, and real external service transactions are distinct evidence. A healthy container or passing unit suite does not establish that all cross-service/customer journeys work in a browser.

## Chapter 9 — Strengths, limitations, and future work

### 9.1 Strengths evidenced in implementation

- Clear per-service ownership and separate databases.
- API Gateway routing and internal endpoint protection.
- JWT role checks and Owner ownership verification.
- Court-owned slot HOLD and price snapshots for multi-slot bookings.
- Idempotency records and unique constraints on selected mutations.
- Payment attempts/outbox records and signed VNPay callback validation.
- QR token hashing, one-time-use check-in, and a narrow Demo Check-in Mode.
- Mailpit default that avoids sending local development email to real recipients.

### 9.2 Current limitations

- Cloudinary upload permission is insufficient for the configured account; a key with create/upload access is required.
- VNPay Sandbox transaction and signed IPN/Return sequence remain unverified.
- No browser automation package was available for current visual/authenticated E2E checks.
- Shared `INTERNAL_TOKEN` does not uniquely authenticate a service identity.
- Cross-service operations can fail between commits; there is no distributed transaction. Compensation and retry/reconciliation are service-specific.
- Email delivery does not have a verified general-purpose retry worker in the current source.
- MOCK payment is exposed through the application API; deployment environments should constrain this local demonstration capability.

### 9.3 Future improvements

Use separate service credentials or mTLS for internal identity; add durable retry/reconciliation for cross-service callbacks and email delivery; gate MOCK behavior explicitly by environment; add disposable MySQL concurrency integration tests; add Playwright browser flows and webcam permission scenarios; and validate configured external provider permissions through safe diagnostics.

## Chapter 10 — Conclusion

The project implements a multi-service sports-court booking system with role-based operations, Court-owned slot HOLD, Booking lifecycle, Payment processing, and QR check-in. The current source supports the primary architecture and many business workflows, but final acceptance must keep provider, Docker, browser, and unit-test evidence separate. Cloudinary upload permissions, real VNPay Sandbox callbacks, and browser E2E remain open verification items.

## References and appendices

### Project sources

- Root `docker-compose.yml`, `gateway/nginx.conf`, `.env.example`, `setup.bat`, and `setup.sh`.
- Auth: `services/auth-service/main.py` and `services/auth-service/tests/`.
- Court: `services/court-service/app/models.py`, `routers/`, `hold_sessions.py`, and `tests/`.
- Booking: `services/booking-service/app/models.py`, `api.py`, `integrations.py`, and `tests/`.
- Payment: `services/payment-service/app/models.py`, `api.py`, `vnpay.py`, and `tests/`.
- Course proposal: `Sports_Court_Booking_Proposal.docx`.
- Course report template: root `SOA Project - 2026.pdf` (retained unchanged).

### API route references

Use the service OpenAPI docs at `http://localhost:8001/docs` through `:8004/docs` after local startup. Important customer routes include `POST /api/v1/bookings`, `POST /api/v1/bookings/{booking_id}/claim-checkout`, `POST /api/v1/payments`, MOCK `POST /api/v1/payments/{payment_id}/simulate`, and the VNPay Return/IPN routes in Payment Service. Court HOLD-session routes are internal and are not exposed as public Customer endpoints by the Gateway.

### Diagram sources

Each `.dot` file in `diagrams/` is the editable source for its corresponding PNG. ERD facts are based on the current service models/schema; the consolidated diagram distinguishes physical foreign keys from logical service references.
