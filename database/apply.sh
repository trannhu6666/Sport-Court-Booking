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

apply_directory() {
    service="$1"
    host="$2"
    database="$3"
    directory="/migrations/$service"

    mysql_exec "$host" "$database" --execute="CREATE TABLE IF NOT EXISTS schema_migrations (
        version VARCHAR(255) NOT NULL PRIMARY KEY,
        checksum CHAR(64) NOT NULL,
        status VARCHAR(20) NOT NULL,
        started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        applied_at DATETIME NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"

    for file in "$directory"/*.sql; do
        [ -f "$file" ] || continue
        name=${file##*/}
        version="$service/$name"
        checksum=$(sha256sum "$file" | cut -d ' ' -f 1)
        prior=$(mysql_exec "$host" "$database" --batch --skip-column-names \
            --execute="SELECT CONCAT(status, '|', checksum) FROM schema_migrations WHERE version='$version'")

        if [ -n "$prior" ]; then
            prior_status=${prior%%|*}
            prior_checksum=${prior#*|}
            if [ "$prior_status" = "APPLIED" ] && [ "$prior_checksum" = "$checksum" ]; then
                echo "Already applied: $version"
                continue
            fi
            echo "Migration requires manual review: $version (status=$prior_status)" >&2
            return 1
        fi

        mysql_exec "$host" "$database" --execute="INSERT INTO schema_migrations (version, checksum, status) VALUES ('$version', '$checksum', 'APPLYING')"
        echo "Applying: $version"
        if ! mysql_exec "$host" "$database" < "$file"; then
            echo "Migration failed and remains APPLYING; inspect the database before any retry: $version" >&2
            return 1
        fi
        mysql_exec "$host" "$database" --execute="UPDATE schema_migrations SET status='APPLIED', applied_at=UTC_TIMESTAMP() WHERE version='$version' AND checksum='$checksum' AND status='APPLYING'"
    done
}

apply_directory auth auth-db "$AUTH_DB_NAME"
apply_directory court court-db "$COURT_DB_NAME"
apply_directory booking booking-db "$BOOKING_DB_NAME"
apply_directory payment payment-db "$PAYMENT_DB_NAME"

echo "All database initialization and migration scripts are applied."
