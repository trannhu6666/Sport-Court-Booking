# Team UI Ownership and Integration Responsibilities

## Purpose and source documents

This document records the agreed division of work in:

- `Sports_Court_Booking_Proposal.docx`
- `Sport_Cours_Booking_PhanCong.docx`

The detailed task allocation supplies the page-by-page ownership matrix. The proposal supplies the service decomposition and states the QR responsibility split noted below. This document preserves both sources and marks their QR discrepancy for a team decision; it does not replace either source.

## 1. General rule: one shared frontend

The project has one shared web frontend for Customer, Owner, and Admin roles. All members contribute to it. Each member owns the pages assigned below and their related API integration. Reuse the shared layout and avoid duplicate pages, parallel role portals, and conflicting edits.

Coordinate changes that cross ownership boundaries before editing. Shared navigation, layout, authentication scripts, API clients/contracts, and Gateway routing affect multiple members and require coordination.

## 2. UI ownership matrix

| Member | Customer UI | Owner UI | Admin UI | Other owned work |
|---|---|---|---|---|
| **TV1 — Auth/User** | Login, Register, Profile | Shared Login and Profile | User Management, Court Owner Management | Authentication screens and account-related UI |
| **TV2 — Court/Gateway** | Home, Search Court List, Court Detail, Court Time/Slot Selection | Court Dashboard, Venue Management, Court Management, Schedule Management | Venue Management, Court Management | Nginx Gateway, routing, Docker Compose integration |
| **TV3 — Booking/Payment/QR** | Booking Payment, Booking History, Booking Detail, My Booking QR, Check-in Successful | Bookings, Booking Detail, QR Check-in, Revenue Summary | Booking Dashboard, Booking Management, Check-in Management | Booking/payment/QR UI and related API integration |

The QR Check-in webcam UI appears in TV3's detailed assignment. The Proposal's different wording is recorded under [QR responsibility discrepancy](#5-qr-responsibility-discrepancy); that UI assignment remains subject to team confirmation.

## 3. Backend ownership

| Member | Backend responsibility |
|---|---|
| **TV1** | Auth/User Service; JWT; Google OAuth; roles and account status. |
| **TV2** | Court Service; sports, venues, courts, and slots; Nginx Gateway and routing. |
| **TV3** | Booking Service and booking lifecycle; Payment; QR logic; Gmail notification. |

Each service owner maintains their service implementation and contributes its API documentation, schema/migration or initialization scripts, tests, and run instructions. Each service keeps its own data ownership boundary; cross-service IDs are exchanged through APIs rather than by direct access to another service's database.

## 4. Integration boundaries

- **TV1 → other services:** TV1 provides authentication and JWT. Services use the agreed token and role contract; they must not create an independent customer identity or secret contract without team agreement.
- **TV2 → TV3:** TV2 provides public Court APIs and the selected real `slot_id`. The Customer handoff is:

  `TV2 Court Time → TV3Navigation.startBookingForSlot(slotId) → TV3 Booking Payment`

- **TV3 Booking:** Booking Service accepts the slot ID, derives customer identity from the authenticated JWT, and asks Court to hold the slot. The frontend must not be trusted to supply customer identity or authoritative price.
- **TV3 Payment/booking lifecycle:** TV3 owns payment and booking state transitions, including the result of Court confirmation after payment.
- **TV2 Court/Schedule:** TV2 owns Court and Schedule business rules, including venue/court/slot availability and the Court-side hold/confirm/release operations.
- **QR:** TV3 owns QR generation, validation, check-in business logic, and result UI under the proposed split below. The ownership of webcam/camera integration requires confirmation before either member changes that part of the Owner UI.

Every cross-member handoff should name the **file**, **function/API**, **input**, **output**, and **expected error behavior**. Example: TV2 calls `TV3Navigation.startBookingForSlot(slotId)` with a real numeric slot ID; TV3 navigates to Checkout; Booking may reject a missing slot or a slot that is no longer available, and the UI must show that error without claiming success.

## 5. QR responsibility discrepancy — team decision required

The source documents allocate the Owner QR check-in interface differently:

- **Proposal:** TV3 owns QR Check-in logic; TV2 owns the Owner web interface.
- **Detailed task allocation:** TV3's Owner UI includes “QR Check-in bằng webcam” (QR Check-in using webcam).

These statements overlap on the Owner check-in screen and webcam integration. Do not silently treat either wording as an approved change to the other.

**Proposed split — not approved until the team confirms:**

- TV3 owns QR generation, token validation, single-use/check-in business rules, API integration, and the check-in result UI.
- TV2 assists with webcam/camera integration if the scanner control is implemented in TV2's Owner interface.
- The team confirms who owns the containing Owner page, scanner component, camera permission/error states, and final integration tests before code is moved or duplicated.

## 6. Change coordination and evidence rules

1. Do not modify another member's owned pages or service files without coordination.
2. Coordinate edits to shared layout/navigation, authentication scripts, API clients/contracts, Gateway routing, and Compose configuration with affected owners.
3. Keep one page/component per responsibility; extend shared components instead of creating duplicates.
4. For each cross-member change, document file, interface/function or API, request/input, response/output, authentication requirements, and relevant errors.
5. Label evidence accurately:
   - **Implemented:** code exists; this alone does not prove it runs.
   - **Browser-tested:** the specified flow was exercised in a browser; include reproducible steps and sanitized evidence.
   - **E2E-tested:** the flow passed across the live services and persistence boundary; identify the environment and test data used.
6. Do not claim integration success from hard-coded/demo data, mocked tests, or static source inspection alone.

## 7. Completion checklists

These checklists track each member's assigned work. Mark an item complete only when its implementation and required evidence are available.

### TV1 — Auth/User

- [ ] Customer Login, Register, and Profile UI.
- [ ] Shared Owner Login and Profile UI.
- [ ] Admin User Management and Court Owner Management UI.
- [ ] Auth/User Service, JWT, Google OAuth, role checks, and account-status behavior.
- [ ] Documented Auth API and agreed token/session contract for other services.
- [ ] Auth tests for valid/invalid/expired credentials, roles, account state, and OAuth callbacks.
- [ ] Browser-tested sign-in and authorized navigation; E2E evidence recorded separately.

### TV2 — Court/Gateway

- [ ] Customer Home, Search Court List, Court Detail, and Court Time/Slot Selection UI.
- [ ] Owner Court Dashboard, Venue Management, Court Management, and Schedule Management UI.
- [ ] Admin Venue Management and Court Management UI.
- [ ] Court Service for sports, venues, courts, slots, availability, and agreed Court-side slot operations.
- [ ] Nginx Gateway routes and Docker Compose integration.
- [ ] Documented Court API request/response and error behavior.
- [ ] Court/Gateway tests for availability, concurrent holds, permissions, and routing.
- [ ] Browser-tested Customer selection and TV3 slot handoff; E2E evidence recorded separately.
- [ ] QR webcam ownership/split confirmed with TV3 before finalizing shared scanner work.

### TV3 — Booking/Payment/QR

- [ ] Customer Booking Payment, Booking History, Booking Detail, My Booking QR, and Check-in Successful UI.
- [ ] Owner Bookings, Booking Detail, QR Check-in, and Revenue Summary UI, subject to the QR decision above.
- [ ] Admin Booking Dashboard, Booking Management, and Check-in Management UI.
- [ ] Booking Service and lifecycle; Payment integration; QR generation/validation and check-in rules; Gmail notification.
- [ ] Booking accepts the selected real slot ID and obtains price/customer identity from trusted backend data.
- [ ] Documented Booking/Payment/QR API request/response and error behavior.
- [ ] Tests for booking concurrency, payment idempotency, cancellation, confirmation retries, QR reuse/eligibility, and notification failure.
- [ ] Browser-tested TV2 handoff and Checkout; live service E2E evidence recorded separately.
- [ ] QR webcam responsibility confirmed with TV2 before finalizing scanner integration.

## 8. Open team decisions

- Confirm whether the detailed allocation or the Proposal governs ownership of the Owner QR webcam UI, and approve the proposed split or provide a replacement split.
- Confirm the shared-file review process for layout, navigation, authentication scripts, API clients/contracts, Gateway, and Compose changes.
- Confirm the evidence format and test environment for cross-member browser and E2E sign-off.
