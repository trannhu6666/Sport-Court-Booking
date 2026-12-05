# Sport Court Booking System — Project Report

**Course:** Service-Oriented Architecture
**Repository:** `trannhu6666/Sport-Court-Booking`
**Branch reviewed:** `integration`
**Report updated:** 5 December 2026
**Template:** [`SOA_Project_2026.pdf`](../SOA_Project_2026.pdf)

> This report follows the six-chapter structure in the supplied course template. It reflects the current source, schemas, tests, Compose configuration, and explicitly dated local-runtime evidence. A page or route existing in source is not treated as proof of a live end-to-end workflow. External-provider and browser-test limits are stated separately.

## Contents

1. Introduction
2. Requirements Analysis
3. System Design
4. Implementation
5. Testing and Results
6. Conclusion
7. References and appendices

## Chapter 1 — Introduction

### 1.1 Project overview

Sport Court Booking is a web system for discovering sports facilities, reserving time slots, taking payments, and operating venues. A shared browser frontend serves Customers, Owners, and Admins. Four FastAPI services own their respective business domains and databases behind an Nginx Gateway.

### 1.2 Problem statement

Manual reservations through calls and chat make it difficult to coordinate availability, payment, facility ownership, and check-in. This project applies service ownership and API boundaries to those workflows while retaining a local demonstration environment.

### 1.3 Objectives and scope

The implemented scope includes authentication and roles; sports, venue, court, and schedule management; multi-slot bookings with temporary holds; MOCK and VNPay payment paths; booking history and cancellation; QR check-in; Owner operations; Admin oversight; and optional email and media providers. Provider availability depends on valid credentials and permissions. This course project is not represented as a production payment or identity platform.

### 1.4 Actors and stakeholders

| Actor | Responsibilities |
| --- | --- |
| Customer | Discover active courts, reserve slots, pay, view bookings and QR, cancel eligible bookings |
| Owner | Manage owned venues, courts, schedules, bookings, check-in, walk-ins, and revenue |
| Admin | Manage user accounts and shared catalogue data; monitor system bookings, payments, and check-ins |
| External providers | Google credential verification, SMTP transport, VNPay callbacks, and Cloudinary media hosting |

### 1.5 Report organization

The report follows the supplied template: introduction, requirements analysis, system design, implementation, testing and results, and conclusion. Appendices identify source references and preserved figures.

## Chapter 2 — Requirements Analysis

### 2.1 Functional requirements

| Area | Implemented behavior supported by source |
| --- | --- |
| Authentication | Customer registration, password login, profile operations, JWT roles/status, Admin account controls, optional Google Identity credential verification |
| Court discovery | Public active sports, venues, courts, and slot availability; inactive catalogue records are excluded from new selection |
| Booking | Authenticated Customer books one or more slots on one court and HCMC local date; Court owns availability and price snapshots |
| Payment | One Payment record per Booking; idempotent creation, protected MOCK simulation, and optional signed VNPay URL/Return/IPN processing |
| Owner operations | Ownership-scoped facility/schedule management, booking and walk-in workflows, QR check-in, completion, issue reporting, and revenue views |
| Admin operations | User and catalogue management plus supported system-level booking, payment, check-in, and revenue oversight |
| Notifications | Booking records email outcomes; Payment has a notification/outbox record for Booking callback delivery |

Resource status management is soft deactivation/reactivation. There are no physical-delete operations for Sport, Venue, or Court in the management routes reviewed. Existing history is retained. Public discovery filters inactive Sports, Venues, and Courts so they cannot be selected for new Customer bookings. Existing historical Booking records remain owned and readable through Booking APIs.

### 2.2 Non-functional requirements

The system uses versioned REST APIs (`/api/v1`), backend-enforced JWT role and ownership checks, service-specific databases, internal-token protection for internal APIs, request idempotency on selected mutations, input validation, bounded service-call timeouts, and health checks. Each service owns its data. No distributed transaction spans Auth, Court, Booking, and Payment.

### 2.3 Business rules and use cases

- A multi-slot selection belongs to one Court and one Asia/Ho_Chi_Minh local date; selected slots need not be consecutive.
- Court creates one HOLD session for the selected batch. Expiry is a UTC instant ten minutes from the first successful hold; adding a slot does not extend it.
- Court supplies authoritative slot details and prices. The browser does not determine Customer identity or payable amount.
- Checkout claim freezes the selection. Expired or cancelled sessions cannot be restored by a late confirmation.
- Booking owns booking status. Payment owns payment records. Court owns slot availability, hold state, confirmation, and release.
- A booking QR represents the Booking, not an individual slot. Check-in is subject to payment, booking state, token validity, ownership, and one-time-use checks.
- Offline walk-in payments are recorded through the supported Owner workflow only after receipt is confirmed; a guest account is not fabricated.
- Revenue is based on successful Payment records and `paid_at`; pending, failed, and refunded records are not collected revenue.

**Figure 1. Overall use-case diagram.**

![Overall use-case diagram](diagrams/Overall_Use_Case.png)

Editable source: [`Overall_Use_Case.dot`](diagrams/Overall_Use_Case.dot).

#### Use Case Descriptions

The flows below describe source-supported behavior. Provider-dependent steps remain conditional on configuration and are not claimed as live external transactions.

##### UC-01 — Sign in and manage profile

| Field | Description |
|---|---|
| Use Case ID / Name | UC-01 — Sign in and manage profile |
| Primary Actor | Customer, Owner, or Admin |
| Supporting Actors | Auth Service; optionally Google Identity Services |
| Goal | Authenticate and access role-authorized pages. |
| Preconditions | Account exists and is active; Google Login additionally requires its Client ID and a valid credential. |
| Trigger | User submits password credentials or chooses Google Login. |
| Main Success Flow | Auth verifies credentials/Google token, issues a JWT with identity and role claims, and the frontend restores the session and loads the matching navigation. |
| Alternative Flows | User updates supported profile fields using the authenticated profile endpoint. |
| Exception Flows | Invalid credentials, disabled account, missing Google configuration, invalid credential, or expired token is rejected; protected calls require sign-in again. |
| Postconditions | A valid authenticated session exists; authorization remains enforced by service dependencies. |

##### UC-02 — Discover courts and availability

| Field | Description |
|---|---|
| Use Case ID / Name | UC-02 — Discover courts and availability |
| Primary Actor | Customer |
| Supporting Actors | Court Service; Nginx Gateway |
| Goal | Find active venues/courts and inspect available time slots. |
| Preconditions | Public catalogue and availability APIs are reachable. |
| Trigger | Customer searches, selects a venue/court, or chooses a date. |
| Main Success Flow | Frontend requests sports, venues, courts, and slots from Court APIs and renders returned details and availability. |
| Alternative Flows | Empty results are shown when no matching active courts or available slots exist. |
| Exception Flows | Network or API errors are shown as errors; inactive/unavailable slots cannot be selected. |
| Postconditions | No booking or hold is created by browsing alone. |

##### UC-03 — Create a multi-slot booking and pay

| Field | Description |
|---|---|
| Use Case ID / Name | UC-03 — Create a multi-slot booking and pay |
| Primary Actor | Customer |
| Supporting Actors | Booking Service, Court Service, Payment Service, and optionally VNPay |
| Goal | Reserve selected slots and submit payment. |
| Preconditions | Customer is authenticated; requested slots belong to one court and HCMC date and are available. |
| Trigger | Customer confirms one or more selected slots. |
| Main Success Flow | Booking takes customer identity from JWT, asks Court to create one atomic HOLD session, persists the returned slot/price snapshots, and returns Booking details. Customer claims checkout and creates a Payment. MOCK success is explicitly simulated through the authenticated Payment API; configured VNPay uses a signed redirect URL and signed Return/IPN handling. |
| Alternative Flows | Customer may add or release selected slots while the HOLD is mutable; checkout claim freezes the selection. |
| Exception Flows | Invalid/conflicting slots are rejected; Booking attempts compensation if persistence fails after HOLD creation. An unresolved cross-service failure is surfaced; expiry is the safety net. A provider-return page is not itself proof of payment. |
| Postconditions | Payment state is determined by Payment Service; only successful processing leads to Booking confirmation and Court confirmation. |

##### UC-04 — Review, cancel, and present booking QR

| Field | Description |
|---|---|
| Use Case ID / Name | UC-04 — Review, cancel, and present booking QR |
| Primary Actor | Customer |
| Supporting Actors | Booking Service, Court Service, Payment Service |
| Goal | Review owned bookings, cancel an eligible booking, or present its QR. |
| Preconditions | Customer is authenticated and the Booking belongs to that customer. |
| Trigger | Customer opens booking history/detail, requests cancellation, or opens QR. |
| Main Success Flow | Booking returns the customer's records and supported slot snapshots. Eligible confirmed multi-slot cancellation asks Court to atomically release confirmed memberships, then changes Booking status; QR is available only under supported booking/payment state. |
| Alternative Flows | Legacy single-slot records use the existing legacy cancellation path. |
| Exception Flows | Wrong owner, ineligible state, missing QR, Court failure, or already-used token is rejected safely. No automatic refund is issued for cancellation. |
| Postconditions | Successful cancellation leaves the booking cancelled and Court slots released; payment is not automatically refunded. |

##### UC-05 — Manage owned venues, courts, and schedules

| Field | Description |
|---|---|
| Use Case ID / Name | UC-05 — Manage owned venues, courts, and schedules |
| Primary Actor | Owner |
| Supporting Actors | Court Service; optionally Cloudinary |
| Goal | Maintain the Owner's catalogue and availability. |
| Preconditions | Owner is authenticated; backend verifies ownership for each operation. |
| Trigger | Owner creates/edits a Venue, Court, media item, or schedule. |
| Main Success Flow | Frontend calls the ownership-scoped Court API; Court validates fields and ownership, persists supported changes, and returns the resource. Media is stored only after successful Cloudinary upload. |
| Alternative Flows | Owner can view historical schedules/slots; an eligible future slot may be soft-deactivated or reactivated independently of other generated slots. |
| Exception Flows | Invalid dates, forbidden ownership, occupied slots, invalid media, missing provider configuration, or upload failure returns an error without fake success. |
| Postconditions | Only resources managed by the authenticated Owner are changed. |

##### UC-06 — Create a walk-in booking and record offline payment

| Field | Description |
|---|---|
| Use Case ID / Name | UC-06 — Create a walk-in booking and record offline payment |
| Primary Actor | Owner |
| Supporting Actors | Booking Service, Court Service, Payment Service |
| Goal | Book available slots for a guest and record a received offline payment. |
| Preconditions | Owner is authenticated, manages the selected venue, and guest/contact/slot details pass validation. |
| Trigger | Owner submits the walk-in form and confirms whether offline payment was received. |
| Main Success Flow | Backend verifies venue ownership and availability, creates Booking/slot records without a fabricated Auth Customer, and records a supported offline Payment only after receipt confirmation. |
| Alternative Flows | Payment can remain unpaid when the Owner has not confirmed receipt. |
| Exception Flows | Conflict, invalid ownership, invalid guest input, or persistence failure rejects the operation. |
| Postconditions | Guest booking is visible to authorized management; revenue includes it only when Payment is actually SUCCESS. |

##### UC-07 — Check in a Customer and complete a booking

| Field | Description |
|---|---|
| Use Case ID / Name | UC-07 — Check in a Customer and complete a booking |
| Primary Actor | Owner |
| Supporting Actors | Booking Service; device camera/QR decoder when scanning |
| Goal | Validate a booking QR at the correct managed venue and record check-in/completion. |
| Preconditions | Owner is authenticated; QR is presented and Booking meets payment/status/time eligibility. |
| Trigger | Owner scans/submits a QR token, then completes an eligible checked-in booking. |
| Main Success Flow | Booking validates token, payment, time policy, one-time use, and Owner-to-Venue ownership, records check-in, and permits completion only from the supported checked-in state. |
| Alternative Flows | Manual token entry or narrowly scoped Demo Check-in Mode may be available; the latter bypasses only the time window. |
| Exception Flows | Invalid, expired, used, unpaid, wrong-venue, or wrong-owner token is rejected and audited where supported. |
| Postconditions | Successful check-in is recorded once; an eligible completion updates the Booking lifecycle. |

##### UC-08 — Review revenue and export a report

| Field | Description |
|---|---|
| Use Case ID / Name | UC-08 — Review revenue and export a report |
| Primary Actor | Owner or Admin |
| Supporting Actors | Payment Service; Booking Service where report details are provided |
| Goal | Review payment-backed revenue for an authorized scope and period. |
| Preconditions | User is authenticated with the relevant role; requested date and venue filters are valid. |
| Trigger | User selects a period/filter or exports the current report. |
| Main Success Flow | UI requests supported report/payment pages, restricts results to successful paid transactions and authorized Owner scope, and presents totals/details; CSV export uses the selected scope. |
| Alternative Flows | Empty ranges show no transactions and zero aggregate only when API data confirms that result. |
| Exception Flows | API or pagination errors are surfaced; pending, failed, and refunded payments are not revenue. |
| Postconditions | No payment or booking state is changed by reporting. |

##### UC-09 — Administer users and oversee system resources

| Field | Description |
|---|---|
| Use Case ID / Name | UC-09 — Administer users and oversee system resources |
| Primary Actor | Admin |
| Supporting Actors | Auth, Court, Booking, and Payment Services |
| Goal | Manage supported user/catalogue fields and inspect system-wide operational records. |
| Preconditions | Admin has an active authenticated account and the relevant Admin role. |
| Trigger | Admin opens a directory/catalogue/report or submits a supported status/role change. |
| Main Success Flow | Frontend calls role-protected Admin APIs, resolves owner/resource labels through actual API data, and displays supported paginated or filtered results. |
| Alternative Flows | Admin may deactivate/reactivate supported catalogue resources without physically deleting historical records. |
| Exception Flows | Unsupported actions, invalid status transitions, or authorization failures are rejected by the owning service. |
| Postconditions | Only explicitly supported Admin operations take effect; oversight views are read-only unless a mutation API is present. |

### 2.4 Role and ownership boundaries

The project uses one shared frontend. TV1 owns Auth/User; TV2 owns Court, Gateway, and Customer discovery; TV3 owns Booking, Payment, QR logic, and Customer booking/payment/history screens. Owner QR interface ownership differed between proposal documents; the maintained team allocation records the confirmed split as TV3 QR business/result handling with TV2 support for webcam integration if that UI is hosted in the Owner interface. Cross-service API calls must use the owning service rather than direct database access.

## Chapter 3 — System Design

### 3.1 Service architecture

1. **Nginx Gateway** serves static HTML/CSS/JavaScript and proxies public API paths to the four backend services. Internal-only route prefixes are denied from browser access.
2. **Auth Service** owns users, password hashing, JWTs, profiles, roles, account state, and optional Google credential verification.
3. **Court Service** owns sports, venues, courts, media metadata, slots, HOLD sessions, slot membership snapshots, operation idempotency, and reviews.
4. **Booking Service** owns bookings, booking-slot snapshots, QR tokens, check-in logs, email logs, Owner notifications, and issue records.
5. **Payment Service** owns payment records, attempts, and Payment-to-Booking notification records.
6. **MySQL 8.0** uses separate databases and named volumes for Auth, Court, Booking, and Payment. Cross-service IDs are logical references, not cross-database foreign keys.
7. **Mailpit** is the default local SMTP capture service. Gmail SMTP, Google Login, VNPay Sandbox, and Cloudinary are optional integrations.

**Figure 2. Microservice architecture and service-owned databases.**

![Microservice architecture](diagrams/Microservice_Architecture.png)

Editable source: [`Microservice_Architecture.dot`](diagrams/Microservice_Architecture.dot).

### 3.2 API and service communication

Browsers call the Gateway with a Bearer JWT for protected actions. Booking calls Court’s internal HOLD/session APIs. Payment calls Booking’s internal payment-result callback. Court may call Auth’s internal role lookup for Admin Owner assignment. No service directly reads or writes another service’s database.

The shared `INTERNAL_TOKEN` proves possession of a shared secret; it does not uniquely identify the calling service. The Gateway’s internal-route deny rules and internal network reduce exposure but do not provide per-service identity authentication.

Representative public operations include Auth login/profile, Court discovery, `POST /api/v1/bookings`, `POST /api/v1/bookings/{booking_id}/claim-checkout`, `POST /api/v1/payments`, Payment MOCK simulation at `POST /api/v1/payments/{payment_id}/simulate`, and booking/payment history and management routes. Court HOLD-session operations are internal and are not exposed through the public Gateway.

| Service | Selected routes verified in current source |
| --- | --- |
| Auth | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET/PATCH /api/v1/users/me`, Admin user list/status/role routes |
| Court | `GET /api/v1/sports`, `GET /api/v1/venues`, `GET /api/v1/venues/{venue_id}/courts`, `GET /api/v1/courts/{court_id}/slots`; Admin status updates use `PATCH /api/v1/admin/venues/{venue_id}/status` and `PATCH /api/v1/admin/courts/{court_id}/status`; Sport status uses `PUT /api/v1/admin/sports/{sport_id}`; Owner uses ownership-scoped `PUT /api/v1/owner/venues/{venue_id}`, `/api/v1/owner/courts/{court_id}`, and `PATCH /api/v1/owner/slots/{slot_id}/status` |
| Court internal | `POST /internal/api/v1/hold-sessions`, add/get/release/claim/confirm, and `POST /internal/api/v1/hold-sessions/{session_id}/cancel-confirmed`; mutations require `X-Internal-Token` and `Idempotency-Key` |
| Booking | `POST /api/v1/bookings`, add/release slots, `POST /api/v1/bookings/{booking_id}/claim-checkout`, Customer cancellation, Owner check-in/completion, and Admin list routes |
| Payment | `POST /api/v1/payments`, MOCK simulation, VNPay create URL/Return/IPN, Customer payment lookup, Owner/Admin payment and revenue routes |

### 3.3 Database design and ERDs

| Database | Current ORM/schema tables | Main relationships |
| --- | ---: | --- |
| Auth | 1 (`users`) | Other service databases store logical user IDs |
| Court | 9 | Facility, court, sport, slot, HOLD session, membership, operation, and review relationships |
| Booking | 7 | Booking, child slot snapshots, QR, check-in, email, Owner notification, and issue records |
| Payment | 3 | Payment, attempts, and notification/outbox records |

**Figure 3. Auth physical ERD.**

![Auth ERD](diagrams/Auth_ERD.png)

**Figure 4. Court physical ERD.**

![Court ERD](diagrams/Court_ERD.png)

**Figure 5. Booking physical ERD.** `booking_slots` stores Court-derived slot/date/time/price snapshots; legacy `bookings.slot_id` remains readable. Migration 006 does not backfill old rows into `booking_slots`.

![Booking ERD](diagrams/Booking_erd.png)

Editable source: [`Booking_ERD.dot`](diagrams/Booking_ERD.dot).

**Figure 6. Payment physical ERD.**

![Payment ERD](diagrams/Payment_erd.png)

Editable source: [`Payment_ERD.dot`](diagrams/Payment_ERD.dot).

**Figure 7. Consolidated logical ERD.** Dashed links are logical cross-service references, not MySQL foreign keys.

![Consolidated logical ERD](diagrams/Consolidated_Logical_ERD.png)

### 3.4 Persistence and migration design

Compose SQL is applied by the project migration runner, which tracks version, checksum, and state in each database’s `schema_migrations` table. An unchanged applied migration is skipped; checksum changes or an `APPLYING` state require review. MySQL DDL may implicitly commit, so an interrupted migration is not blindly replayed. The Compose migration runner is distinct from MySQL’s first-initialization SQL mount behavior.

### 3.5 Authentication and authorization

Auth stores PBKDF2 password hashes and issues signed JWTs. The browser’s shared Auth adapter sends `Authorization: Bearer …` to protected Gateway routes. Backend dependencies enforce roles and authenticated principals. Owner operations verify ownership on the server; knowing a resource ID does not grant access. Demo accounts are for local development only.

### 3.6 HOLD, booking, and payment sequence

Court locks and validates the complete requested batch in one database transaction, then returns the HOLD session ID, expiry, and price snapshots. Booking persists its own representation; these two commits are not a distributed transaction. Booking mutations use idempotency keys where supported. Compensation/retry is service-specific, and unresolved cross-service work must be reported rather than described as atomic across databases.

Payment checks the Booking payment context and amount. MOCK success is produced by an authenticated API simulation, not a frontend-only flag. VNPay creates a signed redirect URL; Return and IPN handlers verify signatures. Only a verified provider result is evidence of a real Sandbox transaction. Payment callback delivery to Booking is idempotent within the implemented records.

Booking confirms the Court session after successful payment notification. Confirmed multi-slot cancellation calls Court’s dedicated `cancel-confirmed` operation, releases confirmed slots atomically, and preserves previously released memberships. Booking becomes `CANCELLED` only after Court confirms; no automatic refund is issued. The legacy single-slot cancellation path remains for old records without session data.

### 3.7 QR, notification, and media safeguards

Booking stores a hash of its QR token and tracks one-time use. Demo Check-in Mode is a Booking Service setting, default `false`; it bypasses only the configured time window and retains payment, state, token, ownership, and one-time-use checks.

Mailpit captures local messages and is not evidence of Gmail delivery. Booking records email outcomes in `email_logs`; current source does not establish a general durable automatic email-retry worker. Court persists Cloudinary’s validated secure URL only after upload succeeds. The previously observed provider HTTP 502 indicates the configured account/key lacked upload/create permission; that is not a successful upload.

### 3.8 Seed and local test data

The local demo seed defines one Admin, two Owners, and three Customers, using the documented development password `password123`. It resolves Owner IDs from Auth rather than assuming fixed IDs, assigns two demo venues to each Owner, creates multiple courts per venue, and uses idempotent inserts/updates for sequential reruns. The Court seed provides up to eight one-hour `AVAILABLE` slots per day (08:00–16:00) across 30 rolling HCMC calendar days, skips starts already in the past, and never updates or deletes existing schedule rows. Court has no separate operating-hours table; these hours are seed data, not an established business policy. The latest recorded local aggregate was 4 venues, 9 courts, and 2,133 slots; this is environment evidence, not a portable seed guarantee. The seed guide’s operational warning against concurrent Court seed processes is retained: sequential `NOT EXISTS` prevents ordinary rerun duplicates but does not itself prevent a concurrent race.

## Chapter 4 — Implementation

### 4.1 Technology and deployment

The backend uses Python, FastAPI, SQLAlchemy, and MySQL 8.0. The frontend uses static HTML, Bootstrap, CSS, and vanilla JavaScript. Nginx serves the shared frontend and routes APIs. Docker Compose defines four application services, four service databases, Gateway, Mailpit, and one-shot migration/demo-seed jobs. Default published ports are Auth 8001, Court 8002, Booking 8003, Payment 8004, Gateway 8080, and Mailpit UI 8025. Optional configuration is read from the ignored root `.env`; `.env.example` contains local defaults/placeholders, not production credentials.

### 4.2 Service and UI implementation

| Component | Implementation responsibilities |
| --- | --- |
| Auth | Registration/login, profile, JWT, roles/account state, Admin user operations |
| Court | Active catalogue discovery, Owner/Admin facility management, schedules/slots, atomic HOLD sessions, media uploads |
| Booking | Multi-slot persistence, Customer/Owner/Admin booking operations, cancellation, QR, check-in, notifications, reporting |
| Payment | Payment methods and state, attempts, MOCK simulation, VNPay signing/callback validation, Booking notification |
| Customer UI | Court discovery handoff, booking/checkout/payment, history/detail, QR and check-in result |
| Management UI | Role-dependent Owner/Admin navigation for catalogue, schedules, bookings, check-in, and revenue |

The current Customer Court discovery implementation is in `frontend/assets/js/tv2-court-discovery.js`. It loads active sports and venues, requests a venue's courts, reads date-specific court availability and paginated reviews, and allows selection of up to five future `AVAILABLE` slots for one court/date. On checkout, the authenticated browser sends `POST /api/v1/bookings` with `{"slot_ids":[...]}` and an `Idempotency-Key`; Booking coordinates the Court HOLD session and returns the booking/held-slot state. The UI opens checkout only after validating the `PENDING_PAYMENT` booking, active HOLD session, and returned held slots. This is the current integration path; it is not the older single-`slot_id` session-storage handoff.

The Management UI exposes confirmable status actions: Admin can deactivate/reactivate Sports, Venues, and Courts; Owner can change status only for owned Venues/Courts and eligible Time Slots. Owner slot deactivation is a soft status change from `AVAILABLE` to `INACTIVE`, and reactivation is allowed only for future, non-overlapping slots without an active HOLD. Held, confirmed, booked, and other unsupported states are rejected; no slot row is deleted or existing booking history rewritten. Court has no separate recurring-schedule entity: the action changes only the selected generated slot and leaves other existing slots unchanged; later slot generation is a separate operation. Status changes increment the slot version, and the API returns the updated record. The endpoint is `PATCH /api/v1/owner/slots/{slot_id}/status` with `{"status":"INACTIVE"}` or `{"status":"AVAILABLE"}`; it requires an Owner JWT and checks venue ownership. Customer discovery and HOLD creation accept only `AVAILABLE` slots. The API-backed Admin Check-in screen has a filter and audit table but no summary cards, so no extra KPI cards or synthetic statistics were introduced. UI Preview is explicitly sample-only and does not call mutation APIs.

### 4.3 Setup and configuration

`setup.bat` and `setup.sh` share a compact menu for opening Management/Customer entry points, Mailpit, demo account display, provider settings, Demo Check-in Mode, stopping while retaining volumes, and exiting without stopping services. First-run behavior copies `.env.example` only when `.env` is absent, generates local secrets, starts Compose, waits for migrations/seeding and health checks, then presents the menu. Configuration helpers update their relevant keys without replacing unrelated `.env` lines; secret prompts are hidden. Real Gmail requires an App Password. VNPay IPN registration must also be configured in the Sandbox merchant portal; setting an environment variable alone does not register it.

### 4.4 Management display and interaction refinements

Management timestamps that represent instants are formatted in `Asia/Ho_Chi_Minh`; for example, `2026-11-30T00:00:00Z` displays as `30/11/2026, 07:00`. Explicit positive and negative offsets are converted to Vietnam time. Naive schedule date/time values are treated as HCMC wall-clock values and are not shifted a second time (for example, `08:30` remains `08:30`); date-only values remain dates. Invalid timestamp fields show an unavailable label rather than raw ISO data. Owner/Admin booking lists prefer the Booking's stored court-name snapshot and use the already-loaded Court catalogue only as a fallback; absent historical details are labeled unavailable rather than replaced with internal IDs. The Admin UI also resolves Owner names from the Auth directory, routes overdue bookings through the Booking Gateway location, provides debounced real-time booking search, improves table/action spacing, and exposes a non-submitting password visibility toggle. These changes received automated Node regression tests; this is not browser visual E2E evidence.

#### Targeted issue audit and disposition

| Issue | Current behavior | Root cause / evidence | Change or disposition |
| --- | --- | --- | --- |
| Management timezone consistency | Instant timestamps use the shared `Asia/Ho_Chi_Minh` formatter; date-only values and schedule wall times remain unshifted. | Venue detail had a raw-value fallback when instant parsing failed, which could show a raw ISO string. | Removed the raw fallback. UTC, positive/negative offsets, naive UTC, local wall time, and date-only values have Node regression coverage. |
| “Court unavailable” in Owner/Admin Booking | Booking list/detail prefer the booking's `court_name` snapshot, then consult the already-loaded Court catalogue; missing data is explicitly unavailable. | Booking responses need the optional historical snapshot because a Court catalogue lookup may no longer return inactive/deleted catalogue data. | `BookingRead.court_name` and snapshot serialization are present in current source; the frontend fallback is covered by Node contract tests. No name is hardcoded. |
| Owner overdue bookings | UI calls `GET /api/v1/owner/overdue-bookings`; Nginx routes that prefix to Booking Service; Booking enforces Owner role and venue ownership and returns a list. | The prior reported failure was traced to missing Gateway routing; the route now exists at all three layers. The current Docker engine is inaccessible, so this task could not reproduce the live request or verify a running Owner session. | Kept the explicit route and error-vs-empty handling. API/unit tests cover Owner visibility and non-Owner rejection; live status remains unverified. |
| Admin Check-in summary cards | The API-backed screen has filters, a paginated audit table, and timestamps; it has no summary cards. | No card component exists on this screen, and the API response is a check-in audit list rather than summary totals. | Did not add synthetic cards or unbacked statistics. Table uses the shared Admin table spacing rules. |
| Admin Revenue actions | Refresh and Export CSV appear together in the page heading; date filters remain in the content panel. | Earlier inline View/Print actions duplicated actions or were outside the requested final workflow. | Removed View and Print; existing export behavior remains connected to successful Payment records. |
| Duplicate Customer Name in Admin Booking Detail | One name is shown from the Auth lookup when available, otherwise from the Booking snapshot. | Detail rendering could append both names when both data sources were present. | Removed the duplicate snapshot row while preserving customer contact in the list and using a fallback in details. |
| Borderless Management buttons | Shared `.btn`, icon/close controls, calendar cells, registry tabs, login mode controls, QR controls, and preview role switch have visible borders. | Specialized controls bypass the shared `.btn` style and had transparent/no borders. | Added visible boundaries to those shared/specialized controls and dark-theme variants. |
| Owner Time Slot deactivation | An Owner can soft-deactivate/reactivate an eligible slot in a venue they own. | The prior API exposed slot viewing/editing but no supported status transition for a generated slot. | Added the ownership-checked `PATCH /api/v1/owner/slots/{slot_id}/status`; held/confirmed slots are rejected and historical membership rows remain. |
| Management Login password toggle | Eye control sits inside the password field and toggles visibility without submitting. | Previous flex layout placed the button beside the input instead of within the field. | Positioned the bordered button absolutely within the field container, with input padding and accessible labels. |

**Local seed identities:** 1 Admin, 2 Owners, 3 Customers; all use the development-only password `password123`. Never reuse these accounts in production.

### 4.5 UI preview and evidence

The repository includes a dedicated static Management UI preview at `frontend/management/preview.html`; its run instructions and safety boundaries are documented in [Management UI Preview](../frontend/management/PREVIEW.md). The preview uses sample data, disables mutation and camera actions, and is not evidence of production authentication, authorization, API integration, or browser E2E behavior. No committed screenshot set is referenced here; this avoids linking to preview images that are not present in the current repository tree.

## Chapter 5 — Testing and Results

### 5.1 Test strategy

Automated API/unit tests use isolated SQLite fixtures and mocks where configured; they do not prove MySQL concurrency or live provider behavior. Frontend Node tests verify API calls, role-scoped status controls, rendering contracts, and menu parity; they do not replace pixel-level browser testing. Runtime health, mock integration, browser E2E, and real external transactions are distinct evidence types.

### 5.2 Automated results from this task

The following is the recorded validation snapshot from the 30 November 2026 implementation/UI update. This documentation synchronization on 5 December 2026 did not rerun these suites; therefore, the figures below must not be interpreted as fresh validation of every commit currently on `integration`. Python service suites in that snapshot were invoked from the repository root with each service directory added to `PYTHONPATH` where needed. Browser E2E and live API requests were not run in that validation environment.

| Test | Result | Scope and limits |
| --- | --- | --- |
| `node --test frontend/tests/*.test.js` | 54 passed, 0 failed | Frontend API/state/rendering, Management timezone, Gateway route, lookup/search, and password-toggle regression coverage; not browser E2E |
| `$env:PYTHONPATH=(Get-Location).Path + '\services\booking-service'; pytest services/booking-service/tests -q` | 154 passed | Isolated fixtures/mocks; no live multi-service or MySQL concurrency run |
| `$env:PYTHONPATH=(Get-Location).Path + '\services\payment-service'; pytest services/payment-service/tests -q` | 54 passed | Unit/API tests with mocked Booking integration; no VNPay transaction |
| `pytest services/auth-service/tests -q` | 20 passed | Isolated test application and mocks; declared PyJWT and google-auth dependencies installed in user Python environment for this run; no live Auth DB |
| `$env:PYTHONPATH=(Get-Location).Path + '\services\court-service'; pytest services/court-service/tests -q` | 85 passed | SQLite/API fixtures and mocks; not MySQL concurrency or live Cloudinary verification |
| JavaScript syntax checks | Passed for changed Management scripts | `node --check` results are recorded with this task's validation; syntax checking does not exercise browser layout or camera behavior |
| Graphviz render | Passed for the updated architecture and role/use-case `.dot` sources | Existing PNGs were regenerated and visually inspected; the other ERD diagrams were retained |
| `git diff --check` | Passed | No whitespace errors after the documentation and UI changes |

These are the current rerun results, not the older historical counts above or elsewhere in project notes. The latest backend Docker health evidence described in Section 5.3 remains a separate prior runtime observation and was not rechecked by these unit-test commands.

Auth test setup required PyJWT and google-auth; Court's declared Cloudinary dependency was already installed outside the repository. No dependency manifest was changed. These service suites are not evidence of a real MySQL concurrent workload.

### 5.3 Existing runtime evidence and external integrations

The read-only Compose status check during this task found all 10 long-running services healthy. The migration/seed results and local data counts below are prior runtime evidence, not re-run database counts in this report update. That earlier sequential seed rerun created no duplicate accounts, venues, courts, or slots; recorded counts were 6 Auth users (1 Admin, 2 Owners, 3 Customers), Court 4 venues/9 courts/2,133 slots, Booking 7 bookings/9 booking-slot rows, and Payment 4 pending/3 successful records. Six demo account login/profile checks returned expected roles.

| Integration | Evidence / result | Limitation |
| --- | --- | --- |
| Mailpit | Previously used as local SMTP capture | Does not prove Gmail delivery |
| MOCK Payment | Prior local flow records Payment success and Booking callback | Not VNPay or a real payment |
| VNPay Sandbox | No completed signed Sandbox transaction recorded | Return/IPN end-to-end remains unverified |
| Cloudinary | Prior provider request returned HTTP 502 | Upload/create permission must be corrected; no successful upload is claimed |
| Browser visual/authenticated E2E | Not run | Playwright is not installed and no browser-control tool is available in this environment; camera behavior remains untested |
| `docker compose config --quiet` | Passed | Compose configuration parsed; Docker CLI emitted an access warning for the local Docker config file |
| `docker compose ps --format "{{.Service}} {{.State}} {{.Health}}"` | 10 services running and healthy | Read-only runtime status at the time of this task |
| `docker compose exec -T nginx-gateway nginx -t` | Passed | Read-only syntax check inside the existing healthy Gateway container |
| Setup interactive runtime | Not rerun | Setup scripts were not changed in this task; earlier startup/seed evidence remains historical and menu behavior is covered by existing Node tests |

### 5.4 Warnings and interpretation

The latest backend runs emitted deprecation warnings from Starlette/Pydantic and `datetime.utcnow()` usages; tests still passed. The current runs emitted 300 Court warnings, 105 Booking warnings, 2 Payment warnings, and 3 Auth warnings. These warnings are not treated as test failures, but time handling should continue moving toward timezone-aware UTC datetimes. A green unit suite or healthy container does not establish a successful live Customer journey.

## Chapter 6 — Conclusion

### 6.1 Results

The project implements separate Auth, Court, Booking, and Payment services, a shared Customer/Owner/Admin frontend, Court-owned multi-slot HOLD, Payment callbacks, and QR check-in. This improvement adds an Owner-only, ownership-checked soft status endpoint for eligible Time Slots; preserves released HOLD membership history; clarifies Management timezone rendering; and completes targeted Admin table, detail, and action refinements. Owner overdue-booking retrieval, Court-name snapshot/fallback, and Admin Owner-name resolution are covered by automated tests. Two Graphviz diagrams were reorganized and regenerated. No recurring schedule rows, Booking records, or database migrations were changed.

### 6.2 Limitations and future work

Cloudinary upload permission remains a provider-side blocker; a successful upload is not established. VNPay Sandbox callback and payment remain unverified. This task did not run browser E2E or webcam tests, and it did not rerun the interactive Setup menus. The API-backed Admin Check-in page has no summary cards; it remains a filterable, read-only audit table. The shared internal token does not uniquely identify services; there is no distributed transaction, and cross-service retry/reconciliation remains service-specific. Future work includes per-service credentials or mTLS, disposable MySQL concurrency tests, browser automation, external-provider verification, and durable retry/reconciliation for callbacks and email.

### 6.3 Team contribution boundaries

The shared frontend follows the team’s UI ownership matrix: TV1 owns Auth/User pages and service; TV2 owns Court/Gateway and Customer discovery; TV3 owns Booking/Payment/QR and booking-related screens. Cross-member routes and navigation are integration points and must be coordinated. This work adds one Court Owner API operation for slot status; it reuses the existing `time_slots.status` and `version` columns and requires no schema migration. No Payment, Auth, Gateway, or recurring-schedule business behavior was changed.

## References and appendices

### Project documents and implementation sources

- Course template: [`SOA_Project_2026.pdf`](../SOA_Project_2026.pdf), inspected locally and retained unchanged.
- Project proposal: `Sports_Court_Booking_Proposal.docx`.
- Compose/Gateway: `docker-compose.yml`, `gateway/nginx.conf`, `.env.example`, `setup.bat`, `setup.sh`.
- Auth: `services/auth-service/main.py`, `services/auth-service/requirements.txt`, and `services/auth-service/tests/`.
- Court: `services/court-service/app/models.py`, `app/routers/`, `app/hold_sessions.py`, and `services/court-service/tests/`.
- Booking: `services/booking-service/app/models.py`, `app/api.py`, `app/integrations.py`, and `services/booking-service/tests/`.
- Payment: `services/payment-service/app/models.py`, `app/api.py`, `app/vnpay.py`, and `services/payment-service/tests/`.
- Database definitions and migrations: `database/auth/`, `database/court/`, `database/booking/`, `database/payment/`.

### Preserved diagrams and source files

The `diagrams/` directory retains editable `.dot` source and rendered figures. The ERDs distinguish physical foreign keys from logical references across service-owned databases. Historical duplicate Booking/Payment ERD variants were removed after confirming that this report uses the canonical ERDs above.
