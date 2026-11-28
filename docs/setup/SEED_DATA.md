# Development Seed Data

This guide describes the development-only seed data used to exercise Auth, Court, and booking discovery. It does not authorize resetting databases or deleting Docker volumes.

## Demo identity mapping

The Auth SQL seed inserts these records in this order on a fresh Auth database. The current initialized database was also checked and has the same IDs:

| Role | ID | Demo email |
| --- | ---: | --- |
| ADMIN | 1 | `admin@courtbook.com` |
| CUSTOMER | 2 | `customer@courtbook.com` |
| OWNER | 3 | `owner@courtbook.com` |

Passwords are not documented here. Use the development credentials supplied by the team; never copy production credentials into the repository. `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD` are an optional Auth startup bootstrap for a separately configured Admin, not replacements for the three SQL seed identities.

Court stores `owner_id` as a cross-service ID and has no foreign key to Auth. The demo venues are assigned to Auth Owner ID 3. Before applying Court seeds to a non-fresh or externally populated environment, verify the Owner ID through the Auth service/database owner. Do not disable Court ownership checks to make the mapping work.

## Seed ownership and data

| Data | Owner | Source | Fresh database behavior |
| --- | --- | --- | --- |
| Users | TV1 Auth | `database/auth/001_create_auth_schema.sql`, `database/auth/002_seed_demo_users.sql` | Schema and three demo identities are initialized by MySQL. |
| Sports, venues, courts, slots | TV2 Court | `database/court/soa_court_db.sql` | Creates Court tables and inserts the demo catalogue plus next-day availability. |
| Bookings and QR/check-in/email records | TV3 Booking | `database/booking/*.sql` | Schema only; start transaction data empty and create it through the APIs. |
| Payments and notification outbox | TV3 Payment | `database/payment/*.sql` | Schema only; create payments through the APIs. |

Current demo catalogue IDs are sports 1–5, venues 1–2, and courts 1–4 on a fresh database. The current Court database was verified to contain these same IDs. Do not rely on these IDs in a non-fresh environment without checking the actual rows.

The Court schema has no separate operating-schedule table. Its user-facing schedule is represented by `time_slots`; the seed provides non-overlapping 09:00–10:00 and 10:00–11:00 slots for the next Vietnam-local day on each active demo court when those intervals are free. It calculates the date as UTC + 7 hours, then adds one day.

## Initialization and repeatability

Compose mounts each database directory at `/docker-entrypoint-initdb.d`. MySQL executes those files only when the corresponding data directory is first initialized. Recreating a container while retaining its named volume does not re-run the SQL initialization.

The Court SQL uses `CREATE TABLE IF NOT EXISTS`, `INSERT IGNORE` for the catalogue, and overlap checks before adding time slots. It repairs `owner_id` only for the two known demo venue IDs/names when they still have the prior incorrect Customer ID 2. Other venue ownership and existing slots are left unchanged. Re-running it on the same Vietnam-local date does not duplicate catalogue rows or slot intervals. A later run seeds the next day, so previously seeded slots remain as history and are not deleted.

**Run Court seed executions sequentially only.** Do not start two or more Court seed processes at the same time, and wait for the current run to finish before starting another. The current `NOT EXISTS` overlap checks prevent duplicate slots across sequential runs, but they do not prevent a race condition when runs execute concurrently. The team has accepted this as an operational limitation for Phase 1; no SQL locking mechanism is implemented.

Auth's seed uses `ON DUPLICATE KEY UPDATE` for the three demo identities. Do not re-run that file against a persistent database as a routine refresh: it updates managed demo profile/credential fields. MySQL schema initialization is separate from Court's `Base.metadata.create_all()`: the latter can create missing tables at Court startup but does not seed rows or alter existing table definitions.

## Safe application and refresh

1. Keep the existing `.env` private and verify Compose services and databases are healthy with `docker compose ps`.
2. Confirm the Auth demo Owner ID and verify that Court IDs 1 and 2 still refer to the named demo venues before applying the Court SQL to an existing volume.
3. Apply only the Court seed script when the operator has reviewed its exact UPDATE and INSERT statements:

   ```powershell
   docker compose exec -T court-db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE" < /docker-entrypoint-initdb.d/soa_court_db.sql'
   ```

   This script does not drop tables, delete slots, or reset the Court database. Do not run it against an environment whose demo IDs/names do not match the documented mapping.
4. Verify via APIs: Admin sports and venues, Owner venues, Customer venue search, venue detail, and Court slots for the returned court ID and date. Check that seeded slots are `AVAILABLE` and the venue Owner ID is correct.
5. Re-run the Court seed only after reviewing the SQL and then compare the same named rows and time intervals. It is safe to repeat on the same date; a run on a later date intentionally adds next-day slots.

Do not manually seed Booking or Payment rows to populate screens. Use the authenticated Booking/Payment APIs so slot holds, status transitions, IDs, and QR eligibility remain valid. Do not reset any Auth, Court, Booking, or Payment volume as a seed refresh procedure.

## Phase 1 verification (2026-11-29)

- All four MySQL containers and application services were healthy before seed application. Existing Auth/Court volumes were kept.
- The Court seed was applied twice to the same current Court volume. After both runs, the two named demo venues had `owner_id=3`, the four named courts retained IDs 1–4, and there were exactly eight `AVAILABLE` demo intervals on 2026-11-30 (09:00–11:00, split into two adjacent slots per court). The second run did not add duplicate rows.
- Live Gateway requests returned HTTP 200 for public venue search, venue detail, and the seeded court's slot query. The query returned two `AVAILABLE` slots.
- Role checks used short-lived synthetic JWTs signed inside the Auth container; Auth `/users/me` checked each subject and role against the real Auth database. Owner venue list and Admin venue list returned 200; Customer Owner and Admin routes returned 403. This verifies token validation and role routing, but is not password-based login testing.
- Unit suites: Auth 17 passed in the Auth image using temporary SQLite fixtures; Court 14 passed, Booking 82 passed, and Payment 50 passed using isolated SQLite/mocks. These are not live database transaction tests.

Password-based login with the team demo credentials was not tested because the credentials are not present in the repository. No test Booking or Payment was created: those would leave persistent transaction records in the shared databases, and this environment has no disposable transaction database. Verify a booking end-to-end later using explicitly isolated test data. No SMTP, VNPay, or real customer credentials were used.
