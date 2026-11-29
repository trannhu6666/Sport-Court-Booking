# Development Seed Data

This guide describes the deterministic development-only seed and database initialization process. It does not authorize resetting or deleting a database volume.

## Demo identities

On a fresh Auth database, `database/auth/002_seed_demo_users.sql` inserts these users in order. Password hashes use the same PBKDF2-SHA256 parameters as Auth's `hash_password()` implementation.

| Role | ID on a fresh Auth database | Demo email | Local-only password |
| --- | ---: | --- | --- |
| ADMIN | 1 | `admin@courtbook.com` | `LocalAdmin!2026` |
| CUSTOMER | 2 | `customer@courtbook.com` | `LocalCustomer!2026` |
| OWNER | 3 | `owner@courtbook.com` | `LocalOwner!2026` |

These are public local test credentials. Do not reuse them outside a disposable development environment. `AUTH_SEED_ADMIN_EMAIL` and `AUTH_SEED_ADMIN_PASSWORD` optionally add a separately configured bootstrap Admin; they are not needed for the demo identities. On an existing Auth database, user IDs may differ; Court venue ownership must match the actual Auth Owner ID before using those records.

## Seed ownership and contents

| Data | Service owner | SQL source | Fresh database result |
| --- | --- | --- | --- |
| Auth schema and demo accounts | Auth | `database/auth/001_create_auth_schema.sql`, `002_seed_demo_users.sql` | Users, Admin/Customer/Owner test identities |
| Sports, venues, courts, and slots | Court | `database/court/soa_court_db.sql` | Five sports, two demo venues, four courts, and tomorrow's slots |
| Booking, child booking slots, QR/check-in/email records | Booking | `database/booking/*.sql` | Empty transaction tables; create records through APIs |
| Payment, attempts, notification records | Payment | `database/payment/*.sql` | Empty transaction tables; create records through APIs |

Court's schema has no separate operating-schedule table: available hours are represented by `time_slots`. Each active demo court gets three non-overlapping one-hour `AVAILABLE` slots (09:00–10:00, 10:00–11:00, and 11:00–12:00) on the next day in `Asia/Ho_Chi_Minh`, when those intervals are free. This permits choosing non-consecutive slots by skipping the middle interval. Court slot status defaults to `AVAILABLE`.

The two seed venues use Owner ID 3 on a fresh database. The Court SQL only repairs that owner mapping for the two known venue IDs and names when they still reference the prior Customer ID 2; it does not change unrelated venue ownership. Catalogue inserts use fixed IDs and `INSERT IGNORE`. Slot inserts check interval overlap and preserve existing schedules. The SQL is safe for sequential repeats, but Court seed runs must not execute concurrently because `NOT EXISTS` alone cannot prevent a race.

No Booking or Payment rows are seeded. This avoids fabricated transactions and revenue. Exercise regular and walk-in flows through the authenticated APIs so holds, prices, payment notifications, QR eligibility, and audit records are created consistently.

## Initialization and migration tracking

Use the repository root `.env.example` as the single Compose configuration template. After copying it to `.env` and setting local secrets, run:

```powershell
docker compose up -d --build
```

Compose waits until all four MySQL health checks pass, then starts `db-migrations`. That one-shot service applies SQL files from each service directory in lexical order and records each version, SHA-256 checksum, and status in that service's `schema_migrations` table. It then allows the application services to start. A later startup skips files recorded as `APPLIED` only when their checksum still matches.

If a process fails after marking a migration `APPLYING`, startup stops and requires manual schema review. MySQL DDL may implicitly commit, so the runner deliberately does not retry a partial migration. Do not delete the ledger row or rerun a migration until the actual schema has been inspected and a recovery plan approved. A database that predates the migration ledger is not automatically baselined: compare its schema with all SQL files and establish a reviewed baseline before attaching the runner.

The runner order is Auth schema and users; Court schema and catalogue; Booking schema followed by 005, 006, and 007; Payment schema followed by 002, 003, and 004. MySQL initialization and migrations are distinct from SQLAlchemy `create_all()`: `create_all()` can create missing tables at service startup but does not update existing table definitions or apply these versioned SQL files.

`docker compose down` retains named volumes. Do not use `docker compose down -v` as a refresh or routine shutdown. Reinitializing a database requires an explicitly authorized reset of only volumes verified to belong to this disposable project; never reset a shared or non-disposable database.

## Safe verification

After startup:

1. Check `docker compose ps` and confirm the migration job exited successfully and all services are healthy.
2. Inspect `schema_migrations` metadata and `information_schema` for expected tables/columns without querying customer or transaction rows.
3. Sign in with the local demo accounts above; verify the demo Owner's actual ID before relying on it.
4. Use public APIs to verify venues, courts, and future slots. The Court SQL leaves existing slots untouched and only adds intervals that do not overlap.
5. Create booking/payment data through the normal APIs in the disposable local environment. Do not insert historical payments to make reports appear populated.

Do not run Auth seed SQL manually against an existing volume as a routine refresh; it updates the managed demo credential/profile values. Do not run the Court seed script concurrently with another seed process.
