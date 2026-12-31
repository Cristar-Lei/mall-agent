#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

WEB_PORT="$(
  awk '
    /^deployment:/ { in_deployment=1; next }
    in_deployment && /^[^ ]/ { in_deployment=0 }
    in_deployment && /^  host_ports:/ { in_ports=1; next }
    in_ports && /^    web:/ {
      value=$2
      gsub(/[^0-9]/, "", value)
      print value
      exit
    }
    in_ports && /^  [^ ]/ { in_ports=0 }
  ' config/config.yaml
)"
if [[ -z "${WEB_PORT}" ]]; then
  echo "config/config.yaml 中缺少 deployment.host_ports.web" >&2
  exit 1
fi
DEADLINE=$((SECONDS + 90))

wait_for() {
  local name="$1"
  local url="$2"
  local service="$3"
  local body
  while (( SECONDS < DEADLINE )); do
    if body="$(curl -fsS --max-time 4 "$url" 2>/dev/null)"; then
      if printf '%s' "$body" | tr -d ' ' | grep -q "\"status\":\"ok\"" \
        && printf '%s' "$body" | tr -d ' ' | grep -q "\"service\":\"$service\""; then
        printf '  [OK] %-14s %s\n' "$name" "$url"
        return 0
      fi
    fi
    sleep 1
  done
  printf 'Health check failed: %s at %s\n' "$name" "$url" >&2
  return 1
}

echo "Waiting up to 90 seconds for the Docker deployment..."
wait_for web "http://127.0.0.1:${WEB_PORT}/healthz" web
wait_for agent-service "http://127.0.0.1:${WEB_PORT}/api/agent/health" agent-service
wait_for mall-service "http://127.0.0.1:${WEB_PORT}/api/mall/health" mall-service

DEMO_URL="http://127.0.0.1:${WEB_PORT}/"
curl -fsS --max-time 5 "$DEMO_URL" | grep -q 'id="root"'
printf '  [OK] %-14s %s\n' demo-page "$DEMO_URL"

STATUS_URL="http://127.0.0.1:${WEB_PORT}/status"
curl -fsS --max-time 5 "$STATUS_URL" | grep -q 'id="root"'
printf '  [OK] %-14s %s\n' status-page "$STATUS_URL"

PRODUCT_COUNT="$(curl -fsS --max-time 5 "http://127.0.0.1:${WEB_PORT}/api/mall/v1/products" | grep -o '"sku":' | wc -l | tr -d ' ')"
if [[ "$PRODUCT_COUNT" != "9" ]]; then
  echo "Expected 9 seeded products from MySQL, got ${PRODUCT_COUNT}." >&2
  exit 1
fi
printf '  [OK] %-14s MySQL seed returned %s products\n' mysql-seed "$PRODUCT_COUNT"

CART_URL="http://127.0.0.1:${WEB_PORT}/api/mall/v1/cart?customer_id=1"
if ! curl -fsS --max-time 5 "$CART_URL" | tr -d ' ' | grep -q '"customer_id":1'; then
  echo "Shopping cart storage is not ready: ${CART_URL}." >&2
  exit 1
fi
printf '  [OK] %-14s Cart storage responded\n' cart-storage

if [[ "$(docker exec my-mall-session-cache-1 redis-cli ping 2>/dev/null)" != "PONG" ]]; then
  echo "Redis session cache did not answer PING." >&2
  exit 1
fi
printf '  [OK] %-14s Redis PING returned PONG\n' session-cache

if ! docker exec my-mall-session-archive-1 mongosh --quiet \
  --eval "quit(db.hello().isWritablePrimary ? 0 : 1)" >/dev/null 2>&1; then
  echo "MongoDB session archive is not a writable replica-set primary." >&2
  exit 1
fi
printf '  [OK] %-14s MongoDB writable primary\n' session-archive

echo
echo "Self-check passed: six services and storage dependencies are ready."
echo "Open: $STATUS_URL"

