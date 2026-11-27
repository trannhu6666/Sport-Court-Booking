# Team Documentation Audit

**Reviewed:** 2026-11-28
**Current branch:** `feature/tv3-backend`
**Local HEAD during review:** `0ba229f`
**Fetched refs:** TV1 `707238f`, TV2 `59d4133`, TV3 remote `beb3cae`; local TV3 was three commits ahead and had unrelated uncommitted changes.

This report audits the documentation available in the repository and the team source documents. `KEEP` means preserve and use within its stated scope; `UPDATE` means the document contains stale or incomplete guidance and should be revised by its owner. No document was deleted or merged. Historical reports, original UI evidence, and original ERDs were retained because they contain unique provenance or evidence and some are untracked user files.

## 1. Document inventory and decisions

| Document | Current purpose | Decision | Reason | Replacement / Destination |
|---|---|---|---|---|
| `README.md` | Repository landing page linking to team guidance. | UPDATE | It now directs readers to the team guide, while a sanctioned setup/run guide remains missing. | `docs/integration/README.md` is the team entry point; confirm service setup with owners. |
| `Sports_Court_Booking_Proposal.docx` | Official project objectives, scope, suggested services, and broad responsibilities. | KEEP | Primary assignment source; contains distinct service and QR wording. | Used by `team-ui-ownership.md`; do not replace. |
| `../Sport_Cours_Booking_PhanCong.docx` *(outside repository, in adjacent workspace)* | Detailed page, business, service, and report-section allocation. | KEEP | Official detailed task allocation and a source for ownership decisions. | Referenced, not copied; the proposal/allocation remain authoritative originals. |
| `FinalProject_BasicUI.pdf` | Five-page Customer/Owner/Admin wireframe and high-level navigation flow. | KEEP | UI reference; not an API implementation specification. | `docs/integration/team-ui-ownership.md` maps responsibilities without replacing the wireframe. |
| `SOA Project - 2026.pdf` *(untracked)* | Report chapter outline and member assignments. | KEEP | User-owned report planning material; do not delete or treat it as an API contract. | No replacement. |
| `frontend/README.md` | Customer UI ownership, Auth adapter usage, script order, Gateway paths, and browser flow. | KEEP | Current Customer integration guidance; preserves useful interface details. | Linked from the team reading guide. |
| `frontend/management/PREVIEW.md` and `frontend/management/preview.html` | Local, sample-data-only Management UI visual preview and safety boundary. | KEEP | Clearly distinguishes preview from production auth/API behavior; useful UI evidence and not redundant with the API integration guides. | Use only for visual inspection; it is not an authorization or live integration test. |
| `docs/api-endpoints.md` *(modified in working tree)* | TV3 Booking/Payment route reference. | UPDATE | Targeted review corrected the old ports, Court contract, Owner list behavior, response fields, and Payment notification meaning. Pre-existing Auth/session edits remain unstaged. | Current TV3 source and TV2 handover/source; recheck exact revisions before live integration. |
| `docs/frontend-ui-guide.md` | Management UI reuse, routing, and preview notes. | UPDATE | Targeted review corrected the old direct-service URLs and ownership claims; a Management Court route mismatch remains documented for coordination. | Current TV2 Compose/Nginx and service source; local preview and reference asset notes remain useful. |
| `docs/tv3-backend-foundation.md` | Historical implementation narrative for Booking, Payment, migrations, QR, and email. | UPDATE | Contains dated ports, JWT assumptions, and an obsolete Court `hold_id` adapter contract. It is now clearly marked historical and retains unique evidence. | Use current integration guides and source for contracts; preserve this as history. |
| `docs/tv3-external-integration-report.md` | Dated VNPay and Gmail configuration/test evidence (2026-10-31). | KEEP | Historical results and limitations are unique to that test run. | New evidence belongs in a separately dated report; this does not prove current readiness. |
| `docs/tv3-mysql-test-report.md` | Dated MySQL schema and concurrency verification (2026-10-31). | KEEP | Historical read-only database/test evidence. | Retain with its date and branch context; do not present as current run evidence. |
| `docs/tv3-report-readiness.md` | Dated TV3 report-writing readiness assessment (2026-11-01). | KEEP | Historical assessment, not a live integration status page. | New assessment should be separately dated. |
| `docs/test-evidence.md` | Dated test environment, UI screenshots, and test execution evidence (2026-11-01). | KEEP | Records unique run context and caveats; screenshot references depend on it. | Preserve as historical evidence. |
| `docs/test-evidence/test-run-summary.txt` | Sanitized summary of an earlier test run. | KEEP | Evidence artifact with its own run scope. | Linked from the evidence report; not merged because the raw summary is useful provenance. |
| `docs/test-evidence/screenshots/*` | Customer and Management desktop/mobile screenshots from earlier UI preview runs. | KEEP | Visual evidence and reference artifacts; not proof of current API behavior. | Preserve with the dated evidence notes. |
| `docs/archive/tv3-final-audit.md` | Archived TV3 audit dated 2026-10-31. | KEEP | Historical snapshot; its test counts and blockers must not be mistaken for current results. | Retain under `docs/archive/`. |
| `docs/integration/README.md` | Main team reading guide and integration entry point. | UPDATE | Follow-up review corrected stale links/instructions and added the Management Court route mismatch to its conflict register. | This file is the main entry point; unresolved shared decisions remain explicitly pending. |
| `docs/integration/auth-integration-tv1-tv2-tv3.md` | Source-reviewed Auth/JWT/session/Gateway integration summary. | KEEP | Useful cross-team reference with explicit unresolved session behavior and test limitations. | Link from the main guide; verify against current TV1 source before integration. |
| `docs/integration/customer-booking-payment-tv1-tv2-tv3.md` | Customer booking-to-payment workflow and status boundaries. | KEEP | Describes the cross-service flow and links to the more focused slot handoff guide. | No merge; both documents cover different scopes. |
| `docs/integration/customer-court-selection-tv2-tv3.md` | Detailed TV2 selected-slot handoff and Booking checkout integration. | KEEP | Unique TV2-to-TV3 input boundary and test scenarios. | No merge; linked from both role lists. |
| `docs/integration/owner-admin-booking-checkin.md` | Owner/Admin Booking, ownership, QR, and check-in behavior. | UPDATE | Unique API guidance; its prior scanner ownership statement was pending and is now superseded by the confirmed TV3 assignment. | No merge; linked from the main guide. |
| `docs/integration/integration-test-checklist.md` | Cross-team integration test plan. | KEEP | Test plan covers scenarios not replaced by unit reports; cases remain `NOT TESTED` until executed. | No merge; linked as the test entry point. |
| `docs/integration/team-ui-ownership.md` | Consolidated UI/backend ownership and current team decisions. | UPDATE | Preserves the original source wording and records the confirmed four-service/four-database baseline and TV3 Owner QR scanner assignment. | No merge; use with the original assignment sources. |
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

## 2. Initial cleanup outcome

- **Deleted:** none. No candidate met the deletion test: preserve unique useful information, required evidence, and inbound references. Several files are explicitly historical, but historical does not mean redundant.
- **Merged:** none. The integration guides have distinct audiences or boundaries; the reading guide now links them rather than copying their content.
- **At the initial audit:** `docs/integration/README.md` was updated and this audit was created. The API, frontend, and backend notes were left for owner review. The targeted follow-up disposition below supersedes those earlier stale-document notices.
- **Preserved without edits:** all existing user changes, including the working-tree diff in `docs/api-endpoints.md`, untracked diagrams and report PDF, and unrelated Booking/Payment/Management changes.

## 3. Confirmed conflicts and team decisions

| Conflict | Current code/configuration evidence | Conflicting documentation | Status / action |
|---|---|---|---|
| Three-database/module allocation vs four deployed services | Fetched TV2 Compose defines Auth/Court/Booking/Payment containers on 8001/8002/8003/8004, each with its own database; Gateway is 8080. The team has confirmed four services and four databases as the project baseline. | Original assignment wording and older TV3 notes describe three databases or Payment/QR as Booking modules. | **RESOLVED: CONFIRMED TEAM DECISION.** Current-facing docs use four services/four databases; original wording is preserved as historical source material. |
| Old service ports and Court adapter paths | Current TV2 Compose/Nginx use the four ports above and route API prefixes through Gateway. Current Court contract uses `slot_id` paths under `/internal/api/v1/slots/...`. | The API reference and frontend guide have been reconciled. The backend foundation note is explicitly marked historical. | Source/config is clear for the inspected revisions; recheck during integration. |
| Auth database capability vs deployment choice | TV1 Auth supports MySQL and SQLite local development; TV2 Compose supplies a MySQL URL for shared deployment. | Older notes may describe MySQL as the only supported mode or describe a different database split. | Treat Compose's MySQL as the shared deployment choice; TV1/TV2 confirm any deployment change. |
| Customer vs Management session | Customer adapter exposes `window.AUTH.getAccessToken()` and shared `localStorage` keys. Management `api.js` uses `sessionStorage["managementAccessToken"]`. | Shared-session guidance describes one common browser session. | TV1, TV2, and TV3 agree a session handoff before changing shared auth/navigation. |
| QR scanner UI allocation | The detailed allocation assigns the Owner webcam Check-in page to TV3; the team has explicitly confirmed TV3 ownership of the Owner webcam/scanner UI and QR/check-in flow. | The Proposal broadly assigns the Owner interface to TV2. | **RESOLVED: CONFIRMED TEAM DECISION.** Preserve the Proposal wording as source history. Coordinate only shared shell/auth/Gateway integration if affected. |
| Implementation claims vs verification | Source inspection and mocked tests establish local behavior only. The current integration checklist is a plan and labels cases `NOT TESTED`. | Older reports refer to different dates, branches, and environments. | Record implementation, browser verification, and live E2E separately with commit/environment/evidence. |

## 4. Required documentation still missing or stale

- The root README now links to this reading guide. A sanctioned repository setup/Git collaboration guide is still **MISSING**; confirm the run procedure with service owners.
- The TV2 handover is available on `feature/tv2-backend`, but **MISSING** from this branch. Do not copy/recreate it without TV2 approval.
- TV1's detailed Auth contract/API/test plan are available on `feature/tv1-backend`, but **MISSING** from this branch.
- The targeted review below resolves the stale ports, Court contract, Owner list, and Payment notification claims in `docs/api-endpoints.md`; its pre-existing Auth/session diff was preserved.
- `docs/frontend-ui-guide.md` now reflects same-origin Gateway routing, current Owner verification behavior, and the observed TV2-to-TV3 UI handoff status.
- `docs/tv3-backend-foundation.md` is marked historical and points readers to maintained contracts; dated evidence has not been rewritten as current evidence.
- There is no standalone architecture document in this branch. The Proposal and current TV2 handover/Compose/Nginx source serve as the current architecture references until the team provides an approved document.

## 5. Review boundary

This documentation audit inspected the local tree and fetched TV1/TV2/TV3 refs. It did not run application tests, Docker, a browser, or live integrations. No application source, database, migrations, Docker configuration, or team-owned service files were modified. Document contents describing behavior must still be verified against the source branch used for the actual integration.

## 6. Targeted stale-document review — final disposition

**Reviewed:** 2026-11-28. This section supersedes stale-document labels and outdated reasons in the initial inventory above. Compared current local TV3 source (including existing uncommitted source changes, without altering them), `origin/feature/tv2-backend` at `59d4133` (Compose, Gateway, Court routes/schemas and handover), current integration guides, and the available TV1 Auth references. This was static review only; no services, browser tests, or live integrations were run.

| Exact document path | Decision | Reason and verified comparison | Change made in this review |
|---|---|---|---|
| `README.md` | UPDATE | It was only a title and did not point readers to the maintained team guide. A setup/run procedure is still not agreed in this repository. | Added a concise entry point to `docs/integration/README.md` and left run instructions to service owners. |
| `docs/api-endpoints.md` | UPDATE | Old ports and the provisional `hold_id` Court contract contradicted current Compose, TV2's `SlotInternalResponse`/routes, and TV3's `CourtGateway`. The Owner list was also described as blocked despite a current all-owned-venues handler. `BookingRead` does not expose the legacy local `hold_id`; Payment notification is `SENT` for `CONFIRMED` and `CHECKED_IN`, independently of email delivery. | Corrected ports, Court paths/schema/errors, BookingRead fields, Owner list ownership/pagination behavior, check-in end boundary, and callback notification semantics. Preserved the pre-existing Auth/session diff. |
| `docs/frontend-ui-guide.md` | UPDATE | Its direct localhost ports and fail-closed/no-adapter statements no longer matched `config.js`, the Management API client, current Owner handler, or TV2 Compose/Nginx. Management token storage remains separate from Customer storage. Management Court list/slot calls also do not map to the inspected TV2 route/Gateway configuration. | Documented same-origin relative Gateway paths, current upstream service names/ports, backend ownership checks, session mismatch, TV2 discovery handoff status, and the unresolved Court route mismatch. |
| `docs/tv3-backend-foundation.md` | UPDATE | The dated narrative contains obsolete ports, provisional JWT assumptions, and the superseded `/internal/holds/{hold_id}` contract. Other dated test/schema observations remain historical and may retain unique evidence. | Added a prominent historical-only notice and links to maintained references; retained the historical body without presenting its old contract as current. |
| `docs/integration/README.md` | UPDATE | Reading instructions still called the API reference stale and repeated old port warnings, and described the root README as title-only. Those statements became inaccurate after this review. | Updated the reading order and descriptions; retained live-test limits, branch-specific source-of-truth guidance, and unresolved team decisions. |
| `docs/integration/customer-court-selection-tv2-tv3.md` | UPDATE | Its limitations section said the API reference still contained stale ports and proposed paths, now corrected in this review. | Replaced that stale note with a reminder to recheck exact branch revisions and not infer live connectivity. |
| `docs/integration/team-ui-ownership.md` | UPDATE | The document needed to record the confirmed four-service/four-database baseline and TV3's Owner QR webcam/scanner assignment while preserving the original source wording. | Updated to show the current decisions and remove the scanner's pending status. |
| `Sports_Court_Booking_Proposal.docx` | KEEP | This remains an original project source. Its QR wording conflicts with the detailed allocation but must be preserved as evidence, not edited to force consistency. | No change. |
| `../Sport_Cours_Booking_PhanCong.docx` *(adjacent workspace; outside repository)* | KEEP | This remains the detailed task-allocation source. Its QR webcam assignment conflicts with the Proposal; preserve the original and ask the team to decide. | No change. |

### Previous pending decisions now resolved

- **QR webcam/scanner ownership:** Resolved by the team decision supplied for this documentation task: TV3 owns the Owner QR webcam/scanner UI, camera permission/error states, and QR/check-in flow. The Proposal's broader Owner-interface wording remains preserved as original source language.
- **Service/database deployment wording:** Resolved by the team decision supplied for this documentation task: the approved baseline is four microservices and four independent databases. Older three-database/module descriptions remain historical.

### Remaining verified documentation issue

- Booking and Payment checked-in `.env.example` files still advertise legacy per-service JWT/internal-token variable names, while current config reads the agreed shared `JWT_SECRET_KEY`, `JWT_ALGORITHM`, and `INTERNAL_TOKEN`. This is a TV3 configuration/documentation mismatch and requires a separate scoped configuration change; this documentation task records it without modifying config files.

`KEEP` of the original Proposal/allocation documents preserves the source history; the current team decisions above resolve the deployment baseline and scanner assignment. No document was deleted or merged. This follow-up changed documentation only and did not start implementation work.

## 7. Documentation finalization update

**Reviewed:** 2026-11-28, after the team confirmed the architecture and QR ownership decisions. The current-facing guidance was compared with the checked-in TV3 source/config, the locally available `origin/feature/tv2-backend` Compose/Gateway/Court source at `59d4133`, and the supplied team decisions. This review was static; it did not run services or tests.

| Document | Decision | Finalization |
|---|---|---|
| `docs/integration/team-ui-ownership.md` | UPDATE | Records four services/four databases and TV3 ownership of the Owner QR webcam/scanner, permission/error behavior, QR logic, and result UI. Original Proposal wording remains cited as historical source wording. |
| `docs/integration/README.md` | UPDATE | Removes the two resolved items from pending status, records the confirmed baseline and scanner owner, and records the stale TV3 `.env.example` names as a separate mismatch. |
| `docs/integration/owner-admin-booking-checkin.md` | UPDATE | Changes scanner ownership from pending to confirmed while keeping live authorization and browser verification untested. |
| `docs/integration/integration-test-checklist.md` | UPDATE | Assigns scanner UI verification to TV3 and explicitly describes four independent service databases in the deployment case. Test state remains `NOT TESTED`. |
| `docs/api-endpoints.md` | UPDATE | Aligns the internal-auth note with the confirmed shared `INTERNAL_TOKEN` name and TV2 Court handover; retained the existing local Auth/session edits. |
| `docs/tv3-backend-foundation.md` | UPDATE | Adds a current-baseline notice and labels earlier provisional Auth/Court notes as historical. |

### Remaining issues and boundaries

- Booking and Payment `.env.example` files still show legacy per-service JWT/internal-token variable names; current config reads the agreed shared names. This needs a separate TV3 configuration task and was not changed here.
- The Management Court UI route mismatch and the Customer TV2-to-TV3 browser handoff remain documented issues; this task changed documentation only and did not alter application code.
- Historical proposal/task-allocation wording remains intact. The confirmed team decision governs the current implementation; it does not rewrite the source documents.
- No documentation, code, Compose, schema, or environment file was staged or committed. Existing non-documentation working-tree changes were preserved.
