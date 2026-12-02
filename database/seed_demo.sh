#!/bin/sh
set -eu

: "${MYSQL_ROOT_PASSWORD:?MYSQL_ROOT_PASSWORD is required}"
: "${AUTH_DB_NAME:?AUTH_DB_NAME is required}"
: "${COURT_DB_NAME:?COURT_DB_NAME is required}"
: "${BOOKING_DB_NAME:?BOOKING_DB_NAME is required}"
: "${PAYMENT_DB_NAME:?PAYMENT_DB_NAME is required}"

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


echo "Seeding completed demo bookings and visible reviews."
customer_one=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT id FROM users WHERE email='customer@courtbook.com' AND role='CUSTOMER' AND is_active=1")
customer_two=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT id FROM users WHERE email='customer2@courtbook.com' AND role='CUSTOMER' AND is_active=1")
customer_three=$(mysql_value auth-db "$AUTH_DB_NAME" "SELECT id FROM users WHERE email='customer3@courtbook.com' AND role='CUSTOMER' AND is_active=1")
for customer_id in "$customer_one" "$customer_two" "$customer_three"; do
    valid_count "$customer_id"
    [ "$customer_id" -gt 0 ] || { echo "Demo Customer account missing; booking/review seed stopped." >&2; exit 1; }
done

slot_meta() {
    mysql_value court-db "$COURT_DB_NAME" "SELECT CONCAT(ts.id, '|', c.id, '|', v.id)
      FROM time_slots ts JOIN courts c ON c.id=ts.court_id JOIN venues v ON v.id=c.venue_id
      WHERE v.name='$1' AND c.name='$2' AND ts.slot_date='2026-11-15'
        AND ts.start_time='09:00:00' AND ts.end_time='10:00:00'
      ORDER BY ts.id LIMIT 1"
}
meta_one=$(slot_meta "Saigon Sports Arena" "Badminton Court 1")
meta_two=$(slot_meta "Saigon Sports Arena" "Badminton Court 2")
meta_three=$(slot_meta "Saigon Sports Arena" "Pickleball Court 1")
meta_four=$(slot_meta "Greenfield Sports Complex" "Football Pitch 5v5")
for meta in "$meta_one" "$meta_two" "$meta_three" "$meta_four"; do
    [ -n "$meta" ] || { echo "Historical demo slot missing; booking/review seed stopped." >&2; exit 1; }
done
slot_one=$(printf '%s' "$meta_one" | cut -d '|' -f 1); court_one=$(printf '%s' "$meta_one" | cut -d '|' -f 2); venue_one=$(printf '%s' "$meta_one" | cut -d '|' -f 3)
slot_two=$(printf '%s' "$meta_two" | cut -d '|' -f 1); court_two=$(printf '%s' "$meta_two" | cut -d '|' -f 2); venue_two=$(printf '%s' "$meta_two" | cut -d '|' -f 3)
slot_three=$(printf '%s' "$meta_three" | cut -d '|' -f 1); court_three=$(printf '%s' "$meta_three" | cut -d '|' -f 2); venue_three=$(printf '%s' "$meta_three" | cut -d '|' -f 3)
slot_four=$(printf '%s' "$meta_four" | cut -d '|' -f 1); court_four=$(printf '%s' "$meta_four" | cut -d '|' -f 2); venue_four=$(printf '%s' "$meta_four" | cut -d '|' -f 3)

mysql_exec booking-db "$BOOKING_DB_NAME" --init-command="SET
  @customer_one=$customer_one, @customer_two=$customer_two, @customer_three=$customer_three,
  @slot_one=$slot_one, @court_one=$court_one, @venue_one=$venue_one,
  @slot_two=$slot_two, @court_two=$court_two, @venue_two=$venue_two,
  @slot_three=$slot_three, @court_three=$court_three, @venue_three=$venue_three,
  @slot_four=$slot_four, @court_four=$court_four, @venue_four=$venue_four" < /database/seeds/booking_review_demo.sql

booking_one=$(mysql_value booking-db "$BOOKING_DB_NAME" "SELECT id FROM bookings WHERE booking_code='DEMO-REVIEW-001'")
booking_two=$(mysql_value booking-db "$BOOKING_DB_NAME" "SELECT id FROM bookings WHERE booking_code='DEMO-REVIEW-002'")
booking_three=$(mysql_value booking-db "$BOOKING_DB_NAME" "SELECT id FROM bookings WHERE booking_code='DEMO-REVIEW-003'")
booking_four=$(mysql_value booking-db "$BOOKING_DB_NAME" "SELECT id FROM bookings WHERE booking_code='DEMO-REVIEW-004'")
for booking_id in "$booking_one" "$booking_two" "$booking_three" "$booking_four"; do
    valid_count "$booking_id"
    [ "$booking_id" -gt 0 ] || { echo "Completed demo booking missing; review seed stopped." >&2; exit 1; }
done

mysql_exec court-db "$COURT_DB_NAME" --init-command="SET
  @booking_one=$booking_one, @booking_two=$booking_two,
  @booking_three=$booking_three, @booking_four=$booking_four,
  @customer_one=$customer_one, @customer_two=$customer_two, @customer_three=$customer_three,
  @court_one=$court_one, @court_two=$court_two, @court_three=$court_three, @court_four=$court_four" < /database/seeds/review_demo.sql

mysql_exec payment-db "$PAYMENT_DB_NAME" --init-command="SET
  @booking_one=$booking_one, @booking_two=$booking_two,
  @booking_three=$booking_three, @booking_four=$booking_four,
  @customer_one=$customer_one, @customer_two=$customer_two, @customer_three=$customer_three" < /database/seeds/payment_review_demo.sql

review_count=$(mysql_value court-db "$COURT_DB_NAME" "SELECT COUNT(*) FROM court_reviews WHERE booking_id IN ($booking_one,$booking_two,$booking_three,$booking_four) AND status='VISIBLE'")
valid_count "$review_count"
echo "Completed demo bookings: 4; visible demo reviews: $review_count."
