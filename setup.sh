#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

fail() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

create_local_secret() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 32
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c 'import secrets; print(secrets.token_hex(32))'
  else
    fail 'Cannot generate local secrets: install OpenSSL or Python 3, then rerun setup.'
  fi
}

replace_example_secret() {
  local key="$1" value="$2" temp_file line
  temp_file="$(mktemp "$ROOT_DIR/.env.setup-seed.XXXXXX")"
  chmod 600 "$temp_file"
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" == "$key=replace-with-"* ]]; then printf '%s=%s\n' "$key" "$value" >> "$temp_file"
    else printf '%s\n' "$line" >> "$temp_file"; fi
  done < .env
  if mv -f -- "$temp_file" .env; then :; else rm -f -- "$temp_file"; fail 'Could not update the private local environment file.'; fi
}

ENV_CREATED=0
if [[ ! -e .env ]]; then
  [[ -f .env.example ]] || fail 'The repository .env.example file is missing.'
  (umask 077; cp .env.example .env)
  ENV_CREATED=1
  for key in MYSQL_ROOT_PASSWORD AUTH_DB_PASSWORD COURT_DB_PASSWORD BOOKING_DB_PASSWORD PAYMENT_DB_PASSWORD JWT_SECRET_KEY INTERNAL_TOKEN; do
    replace_example_secret "$key" "$(create_local_secret)"
  done
  chmod 600 .env 2>/dev/null || true
  printf 'Created a private local .env and generated local secrets. Secret values were not displayed.\n'
else
  printf 'Existing .env detected; it was not modified.\n'
fi

if (( ENV_CREATED == 0 )); then
  for key in MYSQL_ROOT_PASSWORD AUTH_DB_NAME AUTH_DB_USER AUTH_DB_PASSWORD COURT_DB_NAME COURT_DB_USER COURT_DB_PASSWORD BOOKING_DB_NAME BOOKING_DB_USER BOOKING_DB_PASSWORD PAYMENT_DB_NAME PAYMENT_DB_USER PAYMENT_DB_PASSWORD JWT_SECRET_KEY INTERNAL_TOKEN; do
    if ! grep -Eq "^${key}=.+$" .env || grep -Eq "^${key}=(replace-with-|change-me|changeme)" .env; then
      fail "Required local setting $key is missing or still a template value. Existing .env was preserved; edit it and rerun setup."
    fi
  done
fi

command -v docker >/dev/null 2>&1 || fail 'Docker CLI was not found. Install Docker Desktop or Docker Engine with Compose v2.'
docker compose version >/dev/null 2>&1 || fail 'Docker Compose v2 is unavailable.'
docker info --format '{{.ServerVersion}}' >/dev/null 2>&1 || fail 'Docker Engine is not running or is unavailable to this user.'
docker compose config --quiet || fail 'Compose configuration is invalid. Review .env and docker-compose.yml; secret values are not printed by this script.'

printf '\nBuilding images and starting services. Existing volumes are preserved; missing project volumes may be created.\n'
docker compose up -d --build || fail 'Compose startup failed. Inspect service logs from the menu; no volume is removed by setup.'

wait_one_shot() {
  local service="$1" deadline=$((SECONDS + 300)) ids id state code
  while (( SECONDS < deadline )); do
    ids="$(docker compose ps --all --quiet "$service" 2>/dev/null || true)"
    if [[ -z "$ids" ]]; then sleep 2; continue; fi
    id="${ids%%$'\n'*}"
    state="$(docker inspect --format '{{.State.Status}}' "$id" 2>/dev/null || true)"
    code="$(docker inspect --format '{{.State.ExitCode}}' "$id" 2>/dev/null || true)"
    if [[ "$state" == exited ]]; then
      [[ "$code" == 0 ]] || fail "$service failed (exit code $code); inspect it with docker compose logs $service."
      return 0
    fi
    [[ "$state" == dead ]] && fail "$service stopped unexpectedly; inspect it with docker compose logs $service."
    sleep 2
  done
  fail "$service did not complete within 5 minutes; inspect it with docker compose logs $service."
}

wait_healthy() {
  local deadline=$((SECONDS + 300)) service ids id health state all_ready
  local -a services=(auth-db court-db booking-db payment-db auth-service court-service booking-service payment-service nginx-gateway mailpit)
  printf 'Waiting for service health checks (up to 5 minutes)...\n'
  deadline=$((SECONDS + 300))
  while (( SECONDS < deadline )); do
    all_ready=1
    for service in "${services[@]}"; do
      ids="$(docker compose ps --quiet "$service" 2>/dev/null || true)"
      if [[ -z "$ids" ]]; then all_ready=0; continue; fi
      id="${ids%%$'\n'*}"
      state="$(docker inspect --format '{{.State.Status}}' "$id" 2>/dev/null || true)"
      health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' "$id" 2>/dev/null || true)"
      [[ "$state" == running && "$health" == healthy ]] || all_ready=0
    done
    (( all_ready == 1 )) && return 0
    sleep 3
  done
  docker compose ps
  printf 'ERROR: One or more services did not become healthy within 5 minutes. Review logs; setup did not remove or reset volumes.\n' >&2
  return 1
}

wait_databases_healthy() {
  local deadline=$((SECONDS + 300)) service ids id health state all_ready
  local -a services=(auth-db court-db booking-db payment-db)
  printf 'Waiting for database health checks (up to 5 minutes)...\n'
  while (( SECONDS < deadline )); do
    all_ready=1
    for service in "${services[@]}"; do
      ids="$(docker compose ps --quiet "$service" 2>/dev/null || true)"
      if [[ -z "$ids" ]]; then all_ready=0; continue; fi
      id="${ids%%$'\n'*}"
      state="$(docker inspect --format '{{.State.Status}}' "$id" 2>/dev/null || true)"
      health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' "$id" 2>/dev/null || true)"
      [[ "$state" == running && "$health" == healthy ]] || all_ready=0
    done
    (( all_ready == 1 )) && return 0
    sleep 3
  done
  docker compose ps --all
  printf 'ERROR: One or more databases did not become healthy within 5 minutes.\n' >&2
  return 1
}

wait_one_shot db-migrations
wait_one_shot demo-seed
wait_healthy
printf '\nAll configured services are healthy. Starting the interactive menu.\n'

port_for() {
  local mapping
  mapping="$(docker compose port "$1" "$2" 2>/dev/null || true)"
  if [[ -n "$mapping" ]]; then printf '%s' "${mapping##*:}"; else printf '%s' "$3"; fi
}

open_url() {
  local url="$1"
  if command -v open >/dev/null 2>&1; then open "$url" >/dev/null 2>&1 &
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$url" >/dev/null 2>&1 &
  elif command -v cmd.exe >/dev/null 2>&1; then cmd.exe /c start "" "$url" >/dev/null 2>&1
  else printf 'Open this URL in your browser: %s\n' "$url"; fi
}

show_demo_accounts() {
  cat <<'EOF'
Local demo accounts (development only; do not use in production):
  Admin:    admin@courtbook.com    / password123
  Owner 1:  owner@courtbook.com    / password123
  Owner 2:  owner2@courtbook.com   / password123
  Customer: customer@courtbook.com  / password123
            customer2@courtbook.com / password123
            customer3@courtbook.com / password123
EOF
}

show_demo_accounts
while true; do
  printf '\n=== Sport Court Booking ===\n'
  printf '1) Open Management UI\n2) Open Customer UI\n3) Open API documentation\n4) Open Mailpit\n5) Show demo accounts\n6) Check service health\n7) View service logs\n8) Restart application services\n9) Stop services (keep volumes)\n10) Start services\n11) Configure real Gmail\n12) Configure Google Login\n13) Configure VNPay Sandbox\n14) Configure Cloudinary\n15) Enable/Disable Demo Check-in Mode\n16) Restore local Mailpit email\nQ) Exit without stopping services\n'
  read -r -p 'Select an option: ' option
  case "$option" in
    1|m|M)
      port="$(port_for nginx-gateway 8080 8080)"; open_url "http://localhost:${port}/management/index.html" ;;
    2|c|C)
      port="$(port_for nginx-gateway 8080 8080)"; open_url "http://localhost:${port}/customer/sign-in.html" ;;
    3|d|D)
      for entry in 'auth-service 8001' 'court-service 8002' 'booking-service 8003' 'payment-service 8004'; do
        read -r service container_port <<< "$entry"
        port="$(port_for "$service" "$container_port" "$container_port")"
        open_url "http://localhost:${port}/docs"
      done ;;
    4|l|L)
      port="$(port_for mailpit 8025 8025)"; open_url "http://localhost:${port}" ;;
    5|a|A) show_demo_accounts ;;
    6|h|H) docker compose ps ;;
    7|v|V)
      read -r -p 'Service name (auth-service, court-service, booking-service, payment-service, nginx-gateway, mailpit, auth-db, court-db, booking-db, payment-db, db-migrations, demo-seed): ' service
      case "$service" in auth-service|court-service|booking-service|payment-service|nginx-gateway|mailpit|auth-db|court-db|booking-db|payment-db|db-migrations|demo-seed) docker compose logs --tail 100 "$service" ;; *) printf 'Unknown service.\n' ;; esac ;;
    8|r|R)
      if docker compose restart auth-service court-service booking-service payment-service nginx-gateway mailpit; then
        if wait_healthy; then printf 'Application services restarted and healthy.\n'
        else printf 'ERROR: Restart command succeeded, but one or more services are unhealthy.\n' >&2; fi
      else
        printf 'ERROR: Application service restart failed; check service status and logs.\n' >&2
      fi ;;
    9|s|S)
      read -r -p 'Stop project services now? Named volumes will be retained. [y/N] ' answer
      if [[ "$answer" =~ ^[Yy]$ ]]; then
        if docker compose stop; then
          if running="$(docker compose ps --quiet)" && [[ -z "$running" ]]; then printf 'Project services stopped; named volumes were retained.\n'
          else printf 'ERROR: Stop returned success but service state could not be confirmed as fully stopped.\n' >&2; docker compose ps --all; fi
        else printf 'ERROR: Could not stop all project services. Check service status.\n' >&2; fi
      fi ;;
    10)
      if docker compose start auth-db court-db booking-db payment-db mailpit; then
        if wait_databases_healthy; then
          if docker compose start auth-service court-service booking-service payment-service nginx-gateway; then
            if wait_healthy; then printf 'Services started and healthy; Compose also ran the configured migration and seed dependencies.\n'
            else printf 'ERROR: Services started, but one or more are unhealthy.\n' >&2; fi
          else
            printf 'ERROR: Application service start failed; check service status and logs.\n' >&2
          fi
        else
          printf 'ERROR: Databases did not become healthy; application services were not started.\n' >&2
        fi
      else
        printf 'ERROR: Database start failed; check service status and logs.\n' >&2
      fi ;;
    11) bash "$ROOT_DIR/scripts/setup-config.sh" gmail || printf 'Gmail configuration or service recreation did not complete.\n' >&2 ;;
    12) bash "$ROOT_DIR/scripts/setup-config.sh" google || printf 'Google configuration or service recreation did not complete.\n' >&2 ;;
    13) bash "$ROOT_DIR/scripts/setup-config.sh" vnpay || printf 'VNPay configuration or service recreation did not complete.\n' >&2 ;;
    14) bash "$ROOT_DIR/scripts/setup-config.sh" cloudinary || printf 'Cloudinary configuration or service recreation did not complete.\n' >&2 ;;
    15) bash "$ROOT_DIR/scripts/setup-config.sh" checkin || printf 'Demo Check-in Mode configuration or service recreation did not complete.\n' >&2 ;;
    16) bash "$ROOT_DIR/scripts/setup-config.sh" mailpit || printf 'Mailpit configuration or service recreation did not complete.\n' >&2 ;;
    q|Q)
      if running="$(docker compose ps --quiet)"; then
        if [[ -n "$running" ]]; then printf 'Exiting; one or more project services remain running.\n'
        else printf 'Exiting; no project services are currently running.\n'; fi
      else
        printf 'Exiting; service state could not be verified.\n' >&2
      fi
      exit 0 ;;
    *) printf 'Choose one of the listed options.\n' ;;
  esac
done
