#!/bin/sh
set -eu

: "${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}"
: "${AUTH_DB_NAME:?AUTH_DB_NAME is required}"
: "${COURT_DB_NAME:?COURT_DB_NAME is required}"

export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"

mysql_exec() {
    host="$1"
    database="$2"
    shift 2
    mysql --protocol=TCP --default-character-set=utf8mb4 -h "$host" -u root "$@" "$database"
}

mysql_value() {
    host="$1"
    database="$2"
    query="$3"
    mysql_exec "$host" "$database" --batch --skip-column-names --execute="$query"
}

valid_count() {
    case "$1" in
        ''|*[!0-9]*) echo "Seed query returned an invalid count" >&2; exit 1 ;;
    esac
}

echo "Synchronizing the six local demo accounts (no password values are logged)."
auth_before=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT COUNT(*) FROM users WHERE email IN ('admin@courtbook.com','owner@courtbook.com','owner2@courtbook.com','customer@courtbook.com','customer2@courtbook.com','customer3@courtbook.com')")
valid_count "$auth_before"
mysql_exec auth-db "$AUTH_DB_NAME" < /database/seeds/auth_demo.sql
auth_after=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT COUNT(*) FROM users WHERE email IN ('admin@courtbook.com','owner@courtbook.com','owner2@courtbook.com','customer@courtbook.com','customer2@courtbook.com','customer3@courtbook.com')")
valid_count "$auth_after"
echo "Demo accounts: synchronized=6, created=$((auth_after - auth_before)), already-present=$auth_before."

owner_one=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT id FROM users WHERE email='owner@courtbook.com' AND role='OWNER' AND is_active=1")
owner_two=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT id FROM users WHERE email='owner2@courtbook.com' AND role='OWNER' AND is_active=1")
valid_count "$owner_one"
valid_count "$owner_two"
[ "$owner_one" -gt 0 ] && [ "$owner_two" -gt 0 ] || {
    echo "Demo Owner accounts could not be resolved; Court seed stopped." >&2
    exit 1
}

demo_venues="'Saigon Sports Arena','Greenfield Sports Complex','Riverside Badminton Center','Riverside Tennis Complex'"
venue_query="SELECT COUNT(*) FROM venues WHERE name IN ($demo_venues)"
court_query="SELECT COUNT(*) FROM courts c JOIN venues v ON v.id=c.venue_id WHERE v.name IN ($demo_venues)"
slot_query="SELECT COUNT(*) FROM time_slots ts JOIN courts c ON c.id=ts.court_id JOIN venues v ON v.id=c.venue_id WHERE v.name IN ($demo_venues) AND ts.slot_date BETWEEN DATE(UTC_TIMESTAMP() + INTERVAL 7 HOUR) AND DATE_ADD(DATE(UTC_TIMESTAMP() + INTERVAL 7 HOUR), INTERVAL 29 DAY)"

venues_before=$(mysql_value court-db "$COURT_DB_NAME" "$venue_query")
courts_before=$(mysql_value court-db "$COURT_DB_NAME" "$court_query")
slots_before=$(mysql_value court-db "$COURT_DB_NAME" "$slot_query")
valid_count "$venues_before"
valid_count "$courts_before"
valid_count "$slots_before"

mysql_exec court-db "$COURT_DB_NAME" --init-command="SET @demo_owner_one = $owner_one, @demo_owner_two = $owner_two" < /database/seeds/court_demo.sql

venues_after=$(mysql_value court-db "$COURT_DB_NAME" "$venue_query")
courts_after=$(mysql_value court-db "$COURT_DB_NAME" "$court_query")
slots_after=$(mysql_value court-db "$COURT_DB_NAME" "$slot_query")
valid_count "$venues_after"
valid_count "$courts_after"
valid_count "$slots_after"
echo "Demo venues: created=$((venues_after - venues_before)), already-present=$venues_before, total=$venues_after."
echo "Demo courts: created=$((courts_after - courts_before)), already-present=$courts_before, total=$courts_after."
echo "Demo slots in rolling HCMC 30-day window: created=$((slots_after - slots_before)), already-present=$slots_before, total=$slots_after."
