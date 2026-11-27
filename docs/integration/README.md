# Team Integration Guide — TV1, TV2 and TV3

**Status:** Source-reviewed integration guide; implementation and live integration evidence remain incomplete.
**Last reviewed:** 2026-11-28
**Working branch:** feature/tv3-backend
**Reviewed revisions:** TV1 origin/feature/tv1-backend at 707238f; TV2 origin/feature/tv2-backend at 59d4133; TV3 local HEAD at 5bb69c2 (two commits ahead of the locally available origin/feature/tv3-backend ref). TV3 documentation also reflects uncommitted local source changes listed by Git; those changes are not included in this documentation package. Remote refs were not freshly fetched before source review.

## 1. Purpose

This package records service boundaries, UI ownership, API handoffs, known mismatches, and test evidence needed to integrate the shared Sports Court Booking frontend and backend. It draws on the project proposal, detailed task allocation, Basic UI wireframes, current source on the locally available team refs, and existing integration notes.

The project is a shared web application with Customer, Owner, and Admin experiences. Independent FastAPI services own their data. The browser calls the Nginx Gateway; services communicate with one another using Docker service names and authenticated HTTP APIs. A page, route, test fixture, or document by itself is not evidence that a feature works end to end.

## 2. Team responsibility matrix

| Member | Backend and infrastructure ownership | Customer UI | Owner UI | Admin UI |
|---|---|---|---|---|
| TV1 — Vy | Auth/User Service, JWT, Google OAuth, roles and account status | Login, Register, Profile | Shared Login and Profile | User Management, Court Owner Management |
| TV2 — Như | Court Service, sports, venues, courts, slots; Nginx Gateway, routing, Docker Compose integration | Home, Search Court List, Court Detail, Court Time/Slot Selection | Court Dashboard, Venue Management, Court Management, Schedule Management | Venue Management, Court Management |
| TV3 — Trân | Booking Service and lifecycle, Payment, QR logic, Gmail notification | Booking Payment, Booking History, Booking Detail, My Booking QR, Check-in Successful | Bookings, Booking Detail, QR Check-in, Revenue Summary | Booking Dashboard, Booking Management, Check-in Management |

The detailed assignment and proposal do not describe webcam ownership identically. The proposal says TV3 owns QR logic while TV2 owns the Owner web interface; the detailed assignment names a TV3 Owner webcam QR Check-in page. See [team-ui-ownership.md](team-ui-ownership.md). The camera/scanner split remains **PENDING TEAM CONFIRMATION**; neither member should duplicate or move that UI before agreement.

## 3. Architecture and request flow

| Component | Container port | Docker service name | Database owner |
|---|---:|---|---|
| Nginx Gateway | 8080 | nginx-gateway | — |
| Auth (TV1) | 8001 | auth-service | Auth owns auth_db |
| Court (TV2) | 8002 | court-service | Court owns soa_court_db |
| Booking (TV3) | 8003 | booking-service | Booking owns soa_court_booking_db |
| Payment (TV3) | 8004 | payment-service | Payment owns soa_court_payment_db |

Browser → relative /api/v1/... request with Bearer JWT → Nginx Gateway → owning service → its own database. Booking calls Court using court-service:8002. Payment calls Booking using booking-service:8003. These URLs are from the inspected TV2 Docker Compose and Gateway source.

The TV2 Compose file mounts each database initialization directory into MySQL's entrypoint directory. MySQL imports those scripts when a data directory is initialized for the first time; an existing persistent volume does not automatically rerun changed scripts. No cross-service foreign keys or direct database writes are part of the integration boundary.

The project source allocation document describes three databases and Payment/QR as modules of Booking Service. The later TV2 integration handover and Compose instead define four services and four databases, with separate Booking and Payment services/databases. The inspected TV3 implementation follows the latter arrangement. Confirm that the later four-service deployment is the adopted team decision; do not treat the older allocation wording as silently amended.

The TV1 Auth source accepts a MySQL URL and also contains a SQLite local-development path. TV2 Compose supplies Auth with a MySQL DATABASE_URL and auth_db. Auth docs describe MySQL as the service database, but code capability for SQLite must not be confused with the team deployment choice. No Docker Compose or live database run was performed for this guide.

## 4. Frontend routing and authentication summary

- Browser API requests use same-origin relative paths beginning /api/v1/ through the Gateway on port 8080. Do not put service ports or Docker-only service names in browser requests.
- The inspected TV2 Nginx routes Auth prefixes to auth-service:8001, Court prefixes to court-service:8002, Booking prefixes to booking-service:8003, and Payment prefixes to payment-service:8004. It preserves the public prefix and forwards Authorization. It blocks /internal and /api/v1/internal at the edge.
- Service-to-service requests use Docker DNS names, not localhost: Booking to Court at court-service:8002 and Payment to Booking at booking-service:8003.
- The team handover names the shared JWT settings JWT_SECRET_KEY and JWT_ALGORITHM=HS256 and internal service token INTERNAL_TOKEN. Never place their values in documentation or source. TV2 internal Court calls use X-Internal-Token.
- TV1’s adapter exposes window.AUTH.getAccessToken() and a compatibility window.TV1_AUTH alias. Customer Booking pages load tv1-auth.js before tv3-api.js; TV3 sends Authorization: Bearer <token>. The expected browser storage keys are access_token, user_role, and user_info.
- **Current mismatch:** TV3 Management’s frontend/management/assets/js/api.js uses sessionStorage key managementAccessToken. It does not read TV1’s shared localStorage keys. Coordinate this shared-session integration with TV1 and TV2 before calling Management authentication unified.
- **Current gap:** the inspected TV3 tree contains no frontend/customer/sign-in.html, although the Customer API adapter links to that path on missing/expired sessions. TV1’s branch has the Auth sign-in page. The page handoff/integration must be agreed and tested before the Customer sign-in redirect can be considered complete.

See [Auth integration](auth-integration-tv1-tv2-tv3.md) for actual Auth claims, endpoints, compatibility limits, and test cases.

## 5. Detailed guides

- [Authentication integration: TV1–TV2–TV3](auth-integration-tv1-tv2-tv3.md)
- [Customer booking and payment workflow](customer-booking-payment-tv1-tv2-tv3.md)
- [Owner/Admin bookings and QR check-in](owner-admin-booking-checkin.md)
- [Integration test checklist](integration-test-checklist.md)
- [Existing TV2–TV3 Customer Court selection guide](customer-court-selection-tv2-tv3.md) — preserved and linked; this guide is the detailed selected-slot handoff reference.
- [Team UI ownership and integration boundaries](team-ui-ownership.md)
- [Legacy TV3 API endpoint table](../api-endpoints.md) — contains stale port and Court adapter entries; use source and the current TV2 handover where they conflict. Do not treat the legacy entries as the current shared contract.
- [TV3 backend foundation notes](../tv3-backend-foundation.md) — earlier implementation notes with stale ports and provisional Court/Payment contracts; retain as historical evidence, not as the current integration contract.

## 6. Dependencies and handoffs

| Handoff | Provider → consumer | Interface and data | Dependency / expected failure |
|---|---|---|---|
| Authentication | TV1 → TV2 and TV3 | Auth API issues JWT; consumers verify common signing configuration and read sub/role. Booking also uses the email claim when present. | Missing/invalid/expired token is 401; disallowed role/resource is 403. TV3 verification is stateless and does not query Auth for every request. |
| Court discovery and selection | TV2 → TV3 | TV2 Court Time calls TV3Navigation.startBookingForSlot(slotId) with the real positive slot ID. TV3 stores it in sessionStorage and opens Booking Payment. | Slot availability can change; Booking’s Court hold is final. A missing or no-longer-available slot must remain an error, not a booking success. Browser handoff still needs joint verification. |
| Booking slot hold | TV3 Booking → TV2 Court | POST /internal/api/v1/slots/{slot_id}/hold, JSON {"hold_minutes":10}, X-Internal-Token. Court returns slot, court, venue, owner, amount, status, expiry and version fields. | Court 404 is missing slot; 409 is unavailable/inactive/expired or conflict; internal auth/upstream failures fail closed. |
| Payment result | TV3 Payment → TV3 Booking | GET /internal/bookings/{booking_id}/payment-context and POST /internal/bookings/{booking_id}/payment-result, X-Internal-Token. | Payment amount and customer are checked against Booking data. Payment success is persisted before Booking callback; callback/confirmation may remain pending. |
| Booking confirmation/release | TV3 Booking → TV2 Court | POST confirm or release by slot_id, X-Internal-Token. | Booking becomes CONFIRMED only after Court confirms; failed confirmation remains CONFIRMATION_PENDING. |
| Venue ownership and check-in | TV3 Booking → TV2 Court | GET /internal/api/v1/venues/{venue_id}/ownership?owner_id={owner_id}, X-Internal-Token. Booking derives owner_id from JWT principal. | False excludes/denies; 404 venue is not present; unverifiable upstream errors fail safely. No frontend filtering grants authorization. |
| Confirmation email | TV3 Booking → Gmail SMTP | Booking sends only after CONFIRMED; EmailLog stores the delivery result separately from Payment’s notification outbox. | SMTP failure does not undo payment or confirmed booking. A dedicated email retry worker/route is not implemented. |

## 7. Current integration status

Status labels in this package mean:

- **CONFIRMED CONTRACT:** present in the official handover or agreed source documents.
- **IMPLEMENTED — SOURCE REVIEWED:** code exists in the inspected branch/worktree; execution is not implied.
- **PARTIAL:** only some components or states exist, or another service/configuration is required.
- **PENDING CONFIRMATION:** team decision or shared contract detail is unresolved.
- **NOT TESTED:** no relevant execution evidence was reviewed.

| Area | Current evidence-based status |
|---|---|
| Service ports, shared Gateway paths, TV2 Court internal endpoints | CONFIRMED CONTRACT in the inspected TV2 handover/source. Live routing not tested. |
| TV1 Auth routes, HS256 token issuance, role claims and MySQL Compose wiring | IMPLEMENTED in branch source/config; Auth code also supports local SQLite. Cross-service database/JWT deployment not run here. Older task allocation describes a different three-database service split; team confirmation is needed. |
| Booking creation, slot hold adapter, payment-result transition, cancellation, QR and check-in handlers | IMPLEMENTED in TV3 source. Court/SMTP/live persistence integration is not established by source inspection alone. |
| Owner list and Booking detail authorization | Backend ownership checks exist in the current TV3 working tree; Court calls are mocked in tests. |
| Customer selected-slot bridge | TV3 bridge and Checkout caller exist; current TV2 source branch lacks an implemented browser call/page integration in the inspected revision. |
| Customer login page handoff | PARTIAL: Auth adapter and protected page callers exist; the TV3 branch lacks the referenced sign-in page. |
| Management shared authentication session | MISMATCH: Management client uses sessionStorage managementAccessToken rather than TV1’s agreed shared localStorage session. |
| Payment callback/outbox | IMPLEMENTED locally; callback success is separate from email delivery. No live Payment–Booking test was performed for this documentation task. |
| Existing Booking/Payment unit and mock integration tests | Relevant tests exist for ownership, payment callbacks, QR, and email. They were inspected but not run for this documentation task. |
| End-to-end UI/Gateway/Compose flow | NOT TESTED. |

## 8. Source and documentation discrepancies

| Source | Older/documented version | Current inspected version | Resolution |
|---|---|---|---|
| Detailed task allocation and early API table | Three databases; Payment/QR as Booking modules; example paths include /api/auth and unversioned /api/venues | Later TV2 handover, Compose and current service source define four services/databases and versioned /api/v1 routes | The implementation follows the later four-service layout. Team should confirm that this supersedes the original allocation wording and update the shared allocation/API tables. |
| TV3 backend foundation and legacy docs/api-endpoints.md | Booking/Payment ports 8001/8002 and provisional /internal/holds/{hold_id} adapter | TV2 handover/source uses Booking 8003, Payment 8004, and Court slot_id paths under /internal/api/v1/slots | Follow the current TV2 handover and inspected route schemas; preserve old docs until their owner reviews and updates them. |
| Proposal vs detailed UI allocation | QR logic assigned to TV3 while the Owner web interface is assigned to TV2; detailed allocation names webcam QR Check-in in TV3 Owner UI | Current Management UI includes a webcam scanner and calls TV3 Booking check-in API | Camera/scanner page ownership and support split remain PENDING TEAM CONFIRMATION. |
| Auth docs vs Auth source | Contract docs describe MySQL as Auth DB | Auth source also supports SQLite local development; TV2 Compose supplies MySQL | Keep MySQL for shared Compose unless members approve another deployment choice. |

## 9. How to change a contract safely

1. Identify the owning member and the exact route/file, method, request, response, authentication, and error behavior.
2. Record whether the change is proposed or approved. Shared JWT, API, DB ownership, Gateway, and slot-handoff changes require the affected owners’ agreement.
3. Update the API implementation and OpenAPI/schema, integration documentation, consumer adapter, and contract tests together or in a coordinated sequence.
4. Preserve compatibility or document a migration window where callers already depend on the old contract.
5. Record evidence as unit/mock, service integration, browser-tested, or full E2E. Do not upgrade a status based on code presence alone.

## 10. Blocker and coordination report

For each blocker, record the responsible member, branch/commit, exact file or endpoint, reproduction, expected versus observed behavior, sanitized request/response, and the decision needed. Do not include tokens, passwords, personal data, or private environment values.

Current coordination items are listed in the detailed guides: TV1/TV3 shared authentication and missing Customer sign-in page; TV2/TV3 browser slot handoff and live Court integration; all three members’ QR scanner/camera ownership split; TV1/TV2/TV3 confirmation of deployment database and shared environment behavior.

## 11. Definition of Done for an integrated feature

- The owning page and API behavior match an agreed contract and actual response schema.
- Authentication and resource authorization are enforced by the backend.
- Loading, empty, invalid, unavailable, and success states are honest and recoverable.
- Automated tests cover the owner’s behavior and relevant boundary errors.
- Required dependent services are exercised with the intended integration level; mock evidence is labelled as mock.
- Browser and E2E evidence identify environment, steps, sanitized results, and outstanding failures.
- Documentation links and endpoint examples are current, and all affected members have reviewed the handoff.
