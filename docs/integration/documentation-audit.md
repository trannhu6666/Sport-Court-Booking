# Team Documentation Audit

**Reviewed:** 2026-11-28
**Current branch:** `feature/tv3-backend`
**Local HEAD during review:** `0ba229f`
**Fetched refs:** TV1 `707238f`, TV2 `59d4133`, TV3 remote `beb3cae`; local TV3 was three commits ahead and had unrelated uncommitted changes.

This report audits the documentation available in the repository and the team source documents. `KEEP` means preserve and use within its stated scope; `UPDATE` means the document contains stale or incomplete guidance and should be revised by its owner. No document was deleted or merged. Historical reports, original UI evidence, and original ERDs were retained because they contain unique provenance or evidence and some are untracked user files.

## 1. Document inventory and decisions

| Document | Current purpose | Decision | Reason | Replacement / Destination |
|---|---|---|---|---|
| `README.md` | Repository landing page; currently only a title. | UPDATE | Does not explain setup, architecture, branch workflow, or links to team guidance. | `docs/integration/README.md` is the team entry point; root README still needs a separate owner-approved setup update. |
| `Sports_Court_Booking_Proposal.docx` | Official project objectives, scope, suggested services, and broad responsibilities. | KEEP | Primary assignment source; contains distinct service and QR wording. | Used by `team-ui-ownership.md`; do not replace. |
| `../Sport_Cours_Booking_PhanCong.docx` *(outside repository, in adjacent workspace)* | Detailed page, business, service, and report-section allocation. | KEEP | Official detailed task allocation and a source for ownership decisions. | Referenced, not copied; the proposal/allocation remain authoritative originals. |
| `FinalProject_BasicUI.pdf` | Five-page Customer/Owner/Admin wireframe and high-level navigation flow. | KEEP | UI reference; not an API implementation specification. | `docs/integration/team-ui-ownership.md` maps responsibilities without replacing the wireframe. |
| `SOA Project - 2026.pdf` *(untracked)* | Report chapter outline and member assignments. | KEEP | User-owned report planning material; do not delete or treat it as an API contract. | No replacement. |
| `frontend/README.md` | Customer UI ownership, Auth adapter usage, script order, Gateway paths, and browser flow. | KEEP | Current Customer integration guidance; preserves useful interface details. | Linked from the team reading guide. |
| `frontend/management/PREVIEW.md` and `frontend/management/preview.html` | Local, sample-data-only Management UI visual preview and safety boundary. | KEEP | Clearly distinguishes preview from production auth/API behavior; useful UI evidence and not redundant with the API integration guides. | Use only for visual inspection; it is not an authorization or live integration test. |
| `docs/api-endpoints.md` *(modified in working tree)* | TV3 Booking/Payment endpoint reference. | UPDATE | Its deployment table still lists old service ports and its internal Court section is labeled provisional/outdated. It also has pre-existing uncommitted Auth documentation changes, which were preserved untouched. | Current TV3 source/tests plus the TV2 handover; update the file only after its existing diff is separately reviewed. |
| `docs/frontend-ui-guide.md` | Management UI reuse, routing, and preview notes. | UPDATE | Its service ports and some ownership/API descriptions are stale; its local-preview and reference-asset notes remain useful. | Current team guide plus TV2 Compose/Nginx and service source. Preserve this file until its owner updates it. |
| `docs/tv3-backend-foundation.md` | Historical implementation narrative for Booking, Payment, migrations, QR, and email. | UPDATE | Contains old ports, JWT assumptions, and an obsolete Court `hold_id` adapter contract. | Current integration guides and source. Retain as historical notes; do not use its stale sections as contract. |
| `docs/tv3-external-integration-report.md` | Dated VNPay and Gmail configuration/test evidence (2026-10-31). | KEEP | Historical results and limitations are unique to that test run. | New evidence belongs in a separately dated report; this does not prove current readiness. |
| `docs/tv3-mysql-test-report.md` | Dated MySQL schema and concurrency verification (2026-10-31). | KEEP | Historical read-only database/test evidence. | Retain with its date and branch context; do not present as current run evidence. |
| `docs/tv3-report-readiness.md` | Dated TV3 report-writing readiness assessment (2026-11-01). | KEEP | Historical assessment, not a live integration status page. | New assessment should be separately dated. |
| `docs/test-evidence.md` | Dated test environment, UI screenshots, and test execution evidence (2026-11-01). | KEEP | Records unique run context and caveats; screenshot references depend on it. | Preserve as historical evidence. |
| `docs/test-evidence/test-run-summary.txt` | Sanitized summary of an earlier test run. | KEEP | Evidence artifact with its own run scope. | Linked from the evidence report; not merged because the raw summary is useful provenance. |
| `docs/test-evidence/screenshots/*` | Customer and Management desktop/mobile screenshots from earlier UI preview runs. | KEEP | Visual evidence and reference artifacts; not proof of current API behavior. | Preserve with the dated evidence notes. |
| `docs/archive/tv3-final-audit.md` | Archived TV3 audit dated 2026-10-31. | KEEP | Historical snapshot; its test counts and blockers must not be mistaken for current results. | Retain under `docs/archive/`. |
| `docs/integration/README.md` | Main team reading guide and integration entry point. | UPDATE | Reworked in this task to provide scoped reading orders, missing-document notices, and a conflict register. | This file is now the main entry point. |
| `docs/integration/auth-integration-tv1-tv2-tv3.md` | Source-reviewed Auth/JWT/session/Gateway integration summary. | KEEP | Useful cross-team reference with explicit unresolved session behavior and test limitations. | Link from the main guide; verify against current TV1 source before integration. |
| `docs/integration/customer-booking-payment-tv1-tv2-tv3.md` | Customer booking-to-payment workflow and status boundaries. | KEEP | Describes the cross-service flow and links to the more focused slot handoff guide. | No merge; both documents cover different scopes. |
| `docs/integration/customer-court-selection-tv2-tv3.md` | Detailed TV2 selected-slot handoff and Booking checkout integration. | KEEP | Unique TV2-to-TV3 input boundary and test scenarios. | No merge; linked from both role lists. |
| `docs/integration/owner-admin-booking-checkin.md` | Owner/Admin Booking, ownership, QR, and check-in behavior. | KEEP | Unique backend API and UI ownership notes, including pending scanner decision. | No merge; linked from the main guide. |
| `docs/integration/integration-test-checklist.md` | Cross-team integration test plan. | KEEP | Test plan covers scenarios not replaced by unit reports; cases remain `NOT TESTED` until executed. | No merge; linked as the test entry point. |
| `docs/integration/team-ui-ownership.md` | Consolidated UI/backend ownership and QR discrepancy. | KEEP | Preserves proposal and task allocation without silently choosing between them. | No merge; use with the original assignment sources. |
| `docs/diagrams/Booking_ERD_v2.dot`, `Booking_ERD_v2.png` | Editable Booking ERD and rendered view. | KEEP | Editable and readable forms serve different use cases. | No merge. |
| `docs/diagrams/Payment_ERD_v2.dot`, `Payment_ERD_v2.png` | Editable Payment ERD and rendered view. | KEEP | Editable and readable forms serve different use cases. | No merge. |
| `docs/diagrams/Booking_erd.png`, `Payment_erd.png` *(untracked)* | Original Booking and Payment ERD images. | KEEP | Original historical diagrams; do not remove merely because v2 exists. | v2 files are newer working diagrams but do not erase the originals. |
| `docs/ui-reference/management-web/` | Read-only Management UI reference app, tests, and local assets. | KEEP | Reference source and assets help avoid duplicate UI; includes package/license notes. | No merge; use only within assigned UI ownership. |
| `docs/ui-reference/management-web/assets/vendor/README.md`, `BOOTSTRAP-ASSETS.md`, and license files | Provenance and licenses for vendored UI libraries. | KEEP | Legal/provenance information is unique and should stay with the assets. | Retain beside the vendor assets. |

### Referenced documents available only on other branches

| Document | Current purpose | Decision | Reason | Replacement / Destination |
|---|---|---|---|---|
| `origin/feature/tv2-backend:team_integration_notice.md` | TV2's agreed integration handover. | KEEP | Exists on the fetched TV2 branch and is the primary shared integration reference, but is not present in this TV3 branch. | Read directly from TV2's branch; do not create a duplicate by guessing. |
| `origin/feature/tv1-backend:docs/tv1-auth-contract.md`, `docs/auth.api.md`, `docs/tv1-auth-test-plan.md` | TV1 Auth contract, API details, and test plan. | KEEP | These files exist on the fetched TV1 branch, not in the current TV3 tree. | Read from TV1's branch for Auth implementation/integration/testing. |

## 2. Cleanup outcome

- **Deleted:** none. No candidate met the deletion test: preserve unique useful information, required evidence, and inbound references. Several files are explicitly historical, but historical does not mean redundant.
- **Merged:** none. The integration guides have distinct audiences or boundaries; the reading guide now links them rather than copying their content.
- **Updated:** `docs/integration/README.md` only. `docs/integration/documentation-audit.md` is new. The stale API, frontend, and backend notes are listed for owner-reviewed updates and are clearly demoted in the entry point.
- **Preserved without edits:** all existing user changes, including the working-tree diff in `docs/api-endpoints.md`, untracked diagrams and report PDF, and unrelated Booking/Payment/Management changes.

## 3. Confirmed conflicts and team decisions

| Conflict | Current code/configuration evidence | Conflicting documentation | Required decision |
|---|---|---|---|
| Three-database/module allocation vs four deployed services | Fetched TV2 Compose defines Auth/Court/Booking/Payment containers on 8001/8002/8003/8004, each with a database; Gateway is 8080. | Original allocation wording and older TV3 notes describe three databases or Payment/QR as Booking modules. | TV1, TV2, and TV3 confirm whether the later four-service/four-database arrangement supersedes that wording. |
| Old service ports and Court adapter paths | Current TV2 Compose/Nginx use the four ports above and route API prefixes through Gateway. Current Court contract uses `slot_id` paths under `/internal/api/v1/slots/...`. | `docs/api-endpoints.md`, `docs/frontend-ui-guide.md`, and `docs/tv3-backend-foundation.md` contain older ports and/or `hold_id` paths. | TV3 updates its owned documents; TV2 confirms the shared handover remains current. |
| Auth database capability vs deployment choice | TV1 Auth supports MySQL and SQLite local development; TV2 Compose supplies a MySQL URL for shared deployment. | Older notes may describe MySQL as the only supported mode or describe a different database split. | Treat Compose's MySQL as the shared deployment choice; TV1/TV2 confirm any deployment change. |
| Customer vs Management session | Customer adapter exposes `window.AUTH.getAccessToken()` and shared `localStorage` keys. Management `api.js` uses `sessionStorage["managementAccessToken"]`. | Shared-session guidance describes one common browser session. | TV1, TV2, and TV3 agree a session handoff before changing shared auth/navigation. |
| QR scanner UI allocation | Proposal assigns QR logic to TV3 and says TV2 owns the Owner web interface; detailed allocation assigns a TV3 Owner webcam Check-in page. | The two source documents disagree about the scanner UI boundary. | TV2 and TV3 confirm the split; involve TV1 if shared layout/auth is affected. The proposed split in `team-ui-ownership.md` is not approved. |
| Implementation claims vs verification | Source inspection and mocked tests establish local behavior only. The current integration checklist is a plan and labels cases `NOT TESTED`. | Older reports refer to different dates, branches, and environments. | Record implementation, browser verification, and live E2E separately with commit/environment/evidence. |

## 4. Required documentation still missing or stale

- The root README is only a heading. A repository setup/Git collaboration guide is **MISSING**.
- The TV2 handover is available on `feature/tv2-backend`, but **MISSING** from this branch. Do not copy/recreate it without TV2 approval.
- TV1's detailed Auth contract/API/test plan are available on `feature/tv1-backend`, but **MISSING** from this branch.
- `docs/api-endpoints.md` needs a reviewed update to its old ports and Court section. Its existing local Auth/session edits were not changed or staged by this task.
- `docs/frontend-ui-guide.md` and `docs/tv3-backend-foundation.md` need owner-reviewed stale-section notices or updates; both are identified as historical/non-authoritative in the new reading guide.
- There is no standalone architecture document in this branch. The Proposal and current TV2 handover/Compose/Nginx source serve as the current architecture references until the team provides an approved document.

## 5. Review boundary

This documentation audit inspected the local tree and fetched TV1/TV2/TV3 refs. It did not run application tests, Docker, a browser, or live integrations. No application source, database, migrations, Docker configuration, or team-owned service files were modified. Document contents describing behavior must still be verified against the source branch used for the actual integration.
