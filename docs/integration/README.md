# Team Reading Guide and Integration Entry Point

**Start here before implementing anything.** Read the documents assigned to your role below, then check the actual API contract before connecting services. A feature described in a document is not proof that it is implemented. Verify the current source and tests; record browser and live end-to-end results separately.

This guide is the navigation page for TV1, TV2, and TV3. The proposal and task allocation remain the sources for assigned responsibilities. The TV2 handover on `feature/tv2-backend` is the shared integration reference; its file is not present in this branch. If source code, a handover, and older documentation disagree, use the conflict register below and obtain the named team decision instead of silently rewriting the shared contract.

## How to use this guide

1. Complete the **Common reading order** before implementation.
2. Complete only your member's reading list before implementation, integration, or testing.
3. For an integration, read the TV2 handover from `origin/feature/tv2-backend` and inspect the service source/configuration at the exact branch revision being integrated.
4. Use [the integration test checklist](integration-test-checklist.md) to record evidence. Keep a case `NOT TESTED` until it is actually run.

## Common reading order — all members

| Order | Document | Why you must read it | When |
|---:|---|---|---|
| 1 | `../../Sports_Court_Booking_Proposal.docx` | Project scope, service decomposition, business goals, and original QR responsibility wording. | Before implementation |
| 2 | `../../../Sport_Cours_Booking_PhanCong.docx` *(outside this repository, adjacent workspace file)* | Detailed member and page allocation. Preserve its assignments; coordinate any conflict. | Before implementation |
| 3 | `../../FinalProject_BasicUI.pdf` | Shared Customer, Owner, and Admin wireframe flow and page names. | Before implementation |
| 4 | `team-ui-ownership.md` | Consolidated UI/backend ownership, shared frontend rules, handoffs, and the confirmed TV3 Owner QR webcam/scanner assignment. | Before implementation |
| 5 | `origin/feature/tv2-backend:team_integration_notice.md` | Agreed service ports, shared environment names, Gateway paths, and service-to-service conventions. **Not present in this branch; read it from TV2's branch.** | Before integration |
| 6 | `../../docker-compose.yml` and `../../gateway/nginx.conf` | Actual current deployment wiring, upstreams, public prefixes, and database mounts. Inspect the same TV2 revision as the handover. | Before integration |
| 7 | `../../README.md` | Repository landing page links to this reading guide but does not define environment setup or shared-service run procedures. Confirm those with service owners before starting shared services. | Before implementation |

There is no separate architecture document in this branch. The approved project baseline is four services and four databases; the TV2 handover and Compose/Nginx source describe the current deployment arrangement. Preserve older three-database wording in source documents as historical context. Do not treat the report-outline PDF `../../SOA Project - 2026.pdf` as a service contract.

## TV1 — Auth/User Service

Complete the common list first, then use this role-specific order.

| Order | Document | Why you must read it | When |
|---:|---|---|---|
| 1 | `team-ui-ownership.md` | Confirms TV1 owns Auth/User, Customer Login/Register/Profile, shared Owner Login/Profile, and Admin User/Owner Management. | Before implementation |
| 2 | `auth-integration-tv1-tv2-tv3.md` | Summarizes observed Auth API, JWT claims, browser adapter, Gateway routing, and unresolved Management session mismatch. | Before implementation |
| 3 | `origin/feature/tv1-backend:docs/tv1-auth-contract.md`, `docs/auth.api.md` | TV1's detailed Auth contract and API reference. **These files are not present in the current TV3 branch; read them on TV1's branch.** | Before integration |
| 4 | `frontend/README.md` | Describes the Customer adapter interface and script order used by TV3 pages; coordinate changes to shared authentication. | Before integration |
| 5 | `origin/feature/tv1-backend:docs/tv1-auth-test-plan.md` and `integration-test-checklist.md` | Covers Auth-specific tests and cross-service JWT/session checks. The TV1 test-plan file is branch-only. | Before testing |

Use the shared deployment names `JWT_SECRET_KEY`, `JWT_ALGORITHM`, and `INTERNAL_TOKEN` from the agreed handover. Never put their values in documentation. Current TV1 Auth source supports MySQL deployment and SQLite local development; TV2 Compose selects MySQL. The Owner/Admin frontend session integration is not unified yet; see [the Auth integration guide](auth-integration-tv1-tv2-tv3.md).

## TV2 — Court Service, Gateway, and Court UI

Complete the common list first, then use this role-specific order.

| Order | Document | Why you must read it | When |
|---:|---|---|---|
| 1 | `team-ui-ownership.md` | Confirms TV2 owns Court/Gateway, Customer Home/Search/Detail/Slot Selection, Owner Court/Schedule pages, and Admin Venue/Court pages. | Before implementation |
| 2 | `origin/feature/tv2-backend:team_integration_notice.md` | Agreed Court public/internal APIs, slot hold/confirm/release, shared settings, ports, and Gateway routing. **Read the copy on TV2's branch; it is missing from this branch.** | Before implementation and integration |
| 3 | `customer-court-selection-tv2-tv3.md` | Specifies the TV2 Court Time to TV3 Checkout handoff and the selected `slotId` boundary. | Before integration |
| 4 | `customer-booking-payment-tv1-tv2-tv3.md` | Gives the surrounding Customer flow and states what Booking treats as authoritative. | Before integration |
| 5 | `../../docker-compose.yml`, `../../gateway/nginx.conf`, and the TV2 Court route/schema/auth source | Verify actual service names, ports, path rewrites, schemas, and failure behavior for the exact branch revision. | Before integration |
| 6 | `integration-test-checklist.md` | Covers discovery, selected-slot handoff, invalid/unavailable slots, Gateway, and cross-service tests. | Before testing |

`../frontend-ui-guide.md` describes Management UI structure and current same-origin Gateway use. TV2's current Court/Gateway and UI source remains authoritative for route and schema details; the branch has not yet demonstrated the Customer discovery-to-TV3 browser handoff.

## TV3 — Booking, Payment, QR, and Email

Complete the common list first, then use this role-specific order.

| Order | Document | Why you must read it | When |
|---:|---|---|---|
| 1 | `team-ui-ownership.md` | Confirms TV3's assigned Booking/Payment/QR work, including the Owner webcam/scanner UI. | Before implementation |
| 2 | `customer-booking-payment-tv1-tv2-tv3.md` | Describes Booking creation, payment, confirmation, history, cancellation, and Customer QR boundaries. | Before implementation |
| 3 | `owner-admin-booking-checkin.md` | Describes Owner/Admin Booking and check-in APIs, backend ownership enforcement, and the QR/email boundaries. | Before implementation |
| 4 | `customer-court-selection-tv2-tv3.md` and the TV2 handover | Establish the selected-slot input and Court hold/confirm/release contract; do not trust browser price or identity. | Before integration |
| 5 | `../../services/booking-service/` and `../../services/payment-service/` source, tests, and models | Verify the actual current request/response schemas, status transitions, retry behavior, and tests. | Before integration |
| 6 | `../api-endpoints.md` | TV3 route reference, now reconciled against current TV3 source and TV2 Court source. Recheck it against the exact branch revisions being integrated; it does not prove live service connectivity. | Before integration |
| 7 | `integration-test-checklist.md`, `../test-evidence.md`, and the relevant dated reports under `../` | The checklist is a plan. Reports and screenshots are dated evidence, not proof of current branch or live integration behavior. | Before testing |

`../tv3-backend-foundation.md` is explicitly marked as historical implementation notes. Do not use its point-in-time ports, JWT assumptions, or old `hold_id` description as current contracts.

## Current integration references

- [Authentication integration](auth-integration-tv1-tv2-tv3.md)
- [Customer booking and payment workflow](customer-booking-payment-tv1-tv2-tv3.md)
- [Owner/Admin Booking and QR check-in](owner-admin-booking-checkin.md)
- [Integration test checklist](integration-test-checklist.md) — a plan; all cases are `NOT TESTED` until evidence is recorded.
- [TV2–TV3 Customer Court selection handoff](customer-court-selection-tv2-tv3.md)
- [Team UI ownership and integration responsibilities](team-ui-ownership.md)
- [Documentation audit and conflict register](documentation-audit.md)

The [API endpoint reference](../api-endpoints.md) records TV3 routes and the source-verified Court adapter shape; it must be checked against the exact integration revision. The [TV3 backend foundation notes](../tv3-backend-foundation.md) are historical. The [frontend UI guide](../frontend-ui-guide.md) describes Management UI structure and same-origin Gateway calls, while the TV2 source remains authoritative for Court routes and schemas.

## Conflicts and status

| Topic | Current code/configuration and team decision | Older or conflicting documentation | Status / action |
|---|---|---|---|
| Service/database split | The confirmed baseline is four services and four databases. TV2 Compose defines Auth 8001, Court 8002, Booking 8003, Payment 8004, Gateway 8080, and separate Auth, Court, Booking, and Payment databases. | Older Proposal/task-allocation wording and historical TV3 notes may describe three databases or combine Payment/QR with Booking. | **CONFIRMED TEAM DECISION.** Use four services/four databases in current-facing docs; preserve older source wording as labeled history. |
| Service ports and browser routing | Current TV2 Compose/Nginx route `/api/v1/...` through Gateway 8080 to Auth 8001, Court 8002, Booking 8003, and Payment 8004. | `docs/tv3-backend-foundation.md` records earlier ports as historical implementation notes. The API reference and frontend guide have been reconciled to current source/config. | Source/config is clear; recheck on the branch revision used for integration. TV2 owns Gateway changes. |
| Management Court screen routes | TV2 Court exposes `/api/v1/venues/{venue_id}/courts` and `/api/v1/courts/{court_id}/slots?date=...`; inspected Nginx routes those Court prefixes, not `/api/v1/time-slots`. | Current Management `app.js` calls `/api/v1/courts?venue_id=...` and `/api/v1/time-slots?court_id=...`. | **MISMATCH** in the inspected revisions. Coordinate route mapping between TV2 and the Management UI owner before calling those screens integrated; do not invent a replacement contract. |
| Auth database | Auth source supports MySQL and local SQLite; TV2 Compose configures MySQL for shared deployment. | Older notes may describe one mode as the only supported mode. | MySQL is the deployment setting in Compose; local SQLite support is a development capability. TV1/TV2 confirm deployment changes. |
| Auth session storage | Customer adapter uses shared `localStorage` keys `access_token`, `user_role`, and `user_info`; TV1 exposes `window.AUTH.getAccessToken()`. | Management client currently uses `sessionStorage["managementAccessToken"]`. | **MISMATCH** for shared Management session. TV1, TV2, and TV3 must coordinate before changing shared auth/navigation. |
| QR camera/scanner UI | The confirmed team assignment is TV3, including webcam/scanner UI and QR/check-in behavior. | The Proposal broadly assigns the Owner interface to TV2; the detailed task allocation names the TV3 Owner webcam Check-in page. | **CONFIRMED TEAM DECISION.** Preserve the Proposal as original wording, but do not mark scanner ownership pending. Coordinate only shared shell/Gateway integration as needed. |
| TV3 sample environment files | Current Booking/Payment settings read shared `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `INTERNAL_TOKEN`, and service URLs through environment aliases. Their checked-in `.env.example` files still list legacy per-service JWT/internal-token names. | The examples do not match current config aliases or the agreed shared names. | **MISMATCH.** Update the TV3 examples in a separate configuration task; do not copy example values into real environments. |
| Implementation vs verification | Source and unit/mock tests can establish local behavior only. | Some older reports summarize earlier branches and test runs. | Mark each feature `IMPLEMENTED`, `BROWSER TESTED`, and `LIVE E2E TESTED` separately, with revision and evidence. |

## Coordination rules

- Do not edit another member's owned pages or service without coordination.
- Shared layout, navigation, authentication scripts, API clients/contracts, environment names, and Gateway routes require coordination.
- Every cross-member handoff must state the file or endpoint, function, input, output, and expected error behavior.
- Before marking a contract complete, compare the handover with actual route, schema, authentication, and error-handling code.
- Preserve old documents and user changes until their owner reviews and approves a specific replacement or removal.
