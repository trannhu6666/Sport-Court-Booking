#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
OPTION="${1:-}"
[[ -f "$ENV_FILE" ]] || { printf 'ERROR: .env is missing. Run setup first.\n' >&2; exit 1; }

env_value() {
  local key="$1" line value=""
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" =~ ^[[:space:]]*${key}= ]]; then value="${line#*=}"; fi
  done < "$ENV_FILE"
  value="${value%$'\r'}"
  value="${value#\"}"; value="${value%\"}"
  value="${value#\'}"; value="${value%\'}"
  printf '%s' "$value"
}

read_value() {
  local label="$1" current="${2:-}" required="${3:-false}" entered
  if [[ -n "$current" ]]; then read -r -p "$label (blank keeps current): " entered
  else read -r -p "$label: " entered; fi
  entered="${entered:-$current}"
  if [[ "$required" == true && -z "${entered//[[:space:]]/}" ]]; then
    printf 'ERROR: %s is required; no changes were saved.\n' "$label" >&2; return 1
  fi
  if [[ "$entered" == *$'\n'* || "$entered" == *$'\r'* ]]; then printf 'ERROR: Newlines are invalid in .env values.\n' >&2; return 1; fi
  REPLY="$entered"
}

read_secret() {
  local label="$1" current="${2:-}" entered
  if [[ -n "$current" ]]; then read -r -s -p "$label (blank keeps current): " entered; else read -r -s -p "$label: " entered; fi
  printf '\n'
  REPLY="${entered:-$current}"
  [[ "$REPLY" != *$'\n'* && "$REPLY" != *$'\r'* ]] || { printf 'ERROR: Newlines are invalid in .env values.\n' >&2; return 1; }
}

add_change() { KEYS+=("$1"); VALUES+=("$2"); }

format_env_value() {
  local value="$1"
  [[ "$value" != *$'\n'* && "$value" != *$'\r'* && "$value" != *"'"* ]] || { printf 'ERROR: A value contains characters that cannot be safely represented in .env.\n' >&2; return 1; }
  if [[ "$value" == *[!A-Za-z0-9_./:@+-]* ]]; then printf "'%s'" "$value"; else printf '%s' "$value"; fi
}

save_env() {
  local tmp line key i found formatted
  tmp="$(mktemp "$ROOT_DIR/.env.setup.XXXXXX")"
  chmod 600 "$tmp"
  trap 'rm -f -- "${tmp:-}"' EXIT
  while IFS= read -r line || [[ -n "$line" ]]; do
    key=""
    if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)= ]]; then key="${BASH_REMATCH[1]}"; fi
    found=-1
    for i in "${!KEYS[@]}"; do if [[ "$key" == "${KEYS[$i]}" ]]; then found="$i"; break; fi; done
    if (( found >= 0 )); then
      if [[ " ${WRITTEN[*]-} " != *" ${KEYS[$found]} "* ]]; then
        formatted="$(format_env_value "${VALUES[$found]}")" || { rm -f -- "$tmp"; return 1; }
        printf '%s=%s\n' "${KEYS[$found]}" "$formatted" >> "$tmp"
        WRITTEN+=("${KEYS[$found]}")
      fi
    else
      printf '%s\n' "$line" >> "$tmp"
    fi
  done < "$ENV_FILE"
  for i in "${!KEYS[@]}"; do
    if [[ " ${WRITTEN[*]-} " != *" ${KEYS[$i]} "* ]]; then
      formatted="$(format_env_value "${VALUES[$i]}")" || { rm -f -- "$tmp"; return 1; }
      printf '%s=%s\n' "${KEYS[$i]}" "$formatted" >> "$tmp"
      WRITTEN+=("${KEYS[$i]}")
    fi
  done
  mv -f -- "$tmp" "$ENV_FILE"
  trap - EXIT
}

apply_service() {
  local service="$1" answer
  read -r -p "Recreate $service now to apply the setting? [Y/n] " answer
  answer="$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')"
  case "$answer" in
    ""|y|yes)
      if docker compose -f "$ROOT_DIR/docker-compose.yml" --env-file "$ENV_FILE" up -d --no-deps --force-recreate "$service"; then
        printf '%s was recreated successfully.\n' "$service"
      else
        printf 'Configuration was saved, but %s recreation failed.\n' "$service" >&2
        return 1
      fi ;;
    *) printf 'Configuration saved. Recreate later: docker compose up -d --no-deps --force-recreate %s\n' "$service" ;;
  esac
}

KEYS=(); VALUES=(); WRITTEN=()
service=""
case "$OPTION" in
  checkin)
    current="$(env_value BOOKING_DEMO_CHECKIN_MODE)"
    [[ "$current" == true ]] && state=ENABLED || state=DISABLED
    printf 'Demo Check-in Mode is currently %s.\n' "$state"
    printf 'Enabled mode bypasses only the QR time window; payment, booking state, QR validity, ownership, and one-time-use checks remain enabled.\n'
    read -r -p 'Enable Demo Check-in Mode? [y/N] ' answer
    answer="$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')"
    case "$answer" in y|yes) value=true; state=ENABLED ;; *) value=false; state=DISABLED ;; esac
    add_change BOOKING_DEMO_CHECKIN_MODE "$value"
    printf 'Demo Check-in Mode: %s\n' "$state"
    printf 'A service recreate is required for this environment value to take effect.\n'
    service=booking-service ;;
  gmail)
    printf 'Optional real Gmail delivery; Mailpit remains the local default. Use a Gmail App Password, never your normal account password.\n'
    read_value 'Gmail address' "$(env_value BOOKING_SMTP_USERNAME)" true || exit 1; user="$REPLY"
    [[ "$user" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || { printf 'ERROR: Enter a valid Gmail address; no changes were saved.\n' >&2; exit 1; }
    read_secret 'Gmail App Password' "$(env_value BOOKING_SMTP_APP_PASSWORD)" || exit 1; pass="$REPLY"
    [[ -n "$pass" ]] || { printf 'ERROR: Gmail App Password is required.\n' >&2; exit 1; }
    read_value 'From address' "$(env_value BOOKING_SMTP_FROM)" || exit 1; sender="$REPLY"
    add_change BOOKING_SMTP_HOST smtp.gmail.com; add_change BOOKING_SMTP_PORT 587
    add_change BOOKING_SMTP_USERNAME "$user"; add_change BOOKING_SMTP_APP_PASSWORD "$pass"
    add_change BOOKING_SMTP_FROM "$sender"; add_change BOOKING_SMTP_STARTTLS true
    service=booking-service ;;
  mailpit)
    add_change BOOKING_SMTP_HOST mailpit; add_change BOOKING_SMTP_PORT 1025
    add_change BOOKING_SMTP_USERNAME ''; add_change BOOKING_SMTP_APP_PASSWORD ''
    add_change BOOKING_SMTP_FROM no-reply@sport-court.local; add_change BOOKING_SMTP_STARTTLS false
    service=booking-service ;;
  google)
    printf 'This implementation uses Google Identity Services with a browser Client ID; it has no client-secret or custom callback setting.\n'
    current="$(env_value GOOGLE_CLIENT_ID)"
    if [[ -n "$current" ]]; then
      read -r -p 'Disable Google Login? [y/N] ' answer
      answer="$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')"
      if [[ "$answer" == y || "$answer" == yes ]]; then id=""; else read_value 'Google OAuth Client ID' "$current" true || exit 1; id="$REPLY"; fi
    else
      read_value 'Google OAuth Client ID' '' || exit 1; id="$REPLY"
    fi
    if [[ -n "$id" && ! "$id" =~ \.apps\.googleusercontent\.com$ ]]; then printf 'ERROR: This does not look like a Google web Client ID; no changes were saved.\n' >&2; exit 1; fi
    add_change GOOGLE_CLIENT_ID "$id"; service=auth-service ;;
  vnpay)
    printf 'VNPay Sandbox is optional. Use publicly reachable Gateway callback URLs for local testing; MOCK remains available.\n'
    read_value 'VNPay/TMN Code' "$(env_value VNPAY_TMN_CODE)" true || exit 1; tmn="$REPLY"
    read_secret 'VNPay Hash Secret' "$(env_value VNPAY_HASH_SECRET)" || exit 1; secret="$REPLY"
    [[ -n "$secret" ]] || { printf 'ERROR: VNPay Hash Secret is required.\n' >&2; exit 1; }
    read_value 'Sandbox payment URL' "$(env_value VNPAY_PAYMENT_URL)" true || exit 1; payment="$REPLY"
    read_value 'VNPay Return URL' "$(env_value VNPAY_RETURN_URL)" true || exit 1; ret="$REPLY"
    read_value 'VNPay IPN URL' "$(env_value VNPAY_IPN_URL)" true || exit 1; ipn="$REPLY"
    read_value 'Frontend result URL' "$(env_value VNPAY_FRONTEND_RETURN_URL)" true || exit 1; frontend="$REPLY"
    [[ "$payment" =~ ^https://[^/]+ ]] && [[ "$ret" =~ ^https://[^/]+ ]] && [[ "$ipn" =~ ^https://[^/]+ ]] && [[ "$frontend" =~ ^https?://[^/]+ ]] || { printf 'ERROR: Enter valid HTTPS callback and payment URLs (frontend may use HTTP); no changes were saved.\n' >&2; exit 1; }
    add_change VNPAY_TMN_CODE "$tmn"; add_change VNPAY_HASH_SECRET "$secret"
    add_change VNPAY_PAYMENT_URL "$payment"; add_change VNPAY_RETURN_URL "$ret"
    add_change VNPAY_IPN_URL "$ipn"; add_change VNPAY_FRONTEND_RETURN_URL "$frontend"
    service=payment-service ;;
  cloudinary)
    printf 'Cloudinary API key must have upload/create permission. Credentials are stored only in the ignored root .env file.\n'
    read_value 'Cloud Name' "$(env_value CLOUDINARY_CLOUD_NAME)" true || exit 1; cloud="$REPLY"
    read_value 'API Key' "$(env_value CLOUDINARY_API_KEY)" true || exit 1; key="$REPLY"
    read_secret 'API Secret' "$(env_value CLOUDINARY_API_SECRET)" || exit 1; secret="$REPLY"
    [[ -n "$secret" ]] || { printf 'ERROR: API Secret is required.\n' >&2; exit 1; }
    add_change CLOUDINARY_CLOUD_NAME "$cloud"; add_change CLOUDINARY_API_KEY "$key"; add_change CLOUDINARY_API_SECRET "$secret"
    service=court-service ;;
  *) printf 'Usage: setup-config.sh gmail|mailpit|google|vnpay|cloudinary|checkin\n' >&2; exit 2 ;;
esac

save_env
[[ "$OPTION" == checkin ]] || printf 'Configuration saved. Secret values were not displayed.\n'
apply_service "$service"
