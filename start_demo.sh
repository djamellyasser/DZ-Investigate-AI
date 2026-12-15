#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
STATE="$ROOT/.demo"
LOGS="$STATE/logs"
PIDS="$STATE/pids.tsv"
mkdir -p "$LOGS"
chmod 700 "$STATE" "$LOGS"

stage="startup state"
owns_state=0
run_id=""
fail() { printf 'Demo startup failed [%s]: %s\n' "$stage" "$*" >&2; exit 1; }
cleanup_on_exit() {
  status=$?
  if (( owns_state )) && [[ -f "$PIDS" ]]; then
    flock -u 9
    bash "$ROOT/stop_demo.sh" --quiet "$run_id" || true
  fi
  exit "$status"
}
trap cleanup_on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'fail "Command failed at line $LINENO (exit $?). See $LOGS."' ERR

exec 9>"$STATE/lock"
flock -n 9 || fail "Another demo startup or shutdown is in progress."
[[ ! -e "$PIDS" ]] || fail "Demo state already exists. Run bash stop_demo.sh first."
: > "$PIDS"
owns_state=1
rm -f "$STATE/public_url"
read -r run_id < /proc/sys/kernel/random/uuid
printf '%s\n' "$run_id" > "$STATE/run-id"

stage="prerequisites"
[[ -f "$ROOT/.env" ]] || fail "Missing .env. Copy .env.example to .env and set local PostgreSQL and analyst credentials."
if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
elif [[ -x "$ROOT/backend/.venv/bin/python" ]]; then
  PYTHON="$ROOT/backend/.venv/bin/python"
else
  PYTHON="$(command -v python3 || true)"
fi
[[ -n "${PYTHON:-}" ]] || fail "Python 3 is required."
command -v npm >/dev/null || fail "Node.js and npm are required."
command -v curl >/dev/null || fail "curl is required."
command -v pg_isready >/dev/null || fail "PostgreSQL client tools (pg_isready) are required."
command -v ssh >/dev/null || fail "OpenSSH client is required."
[[ -d "$ROOT/frontend/node_modules" ]] || fail "Frontend dependencies are missing. Run npm ci in frontend first."
for tool in caddy getent timeout ss; do
  command -v "$tool" >/dev/null || fail "$tool is required."
done

stage="Loopback port availability"
for port in 8080 8000; do
  listeners="$(ss -H -ltn "sport = :$port")"
  [[ -z "$listeners" ]] || fail "Port $port is already listening: $listeners"
done

stage="PostgreSQL startup"
DB_CONFIG_RAW="$("$PYTHON" - <<'PY'
import sys
sys.path.insert(0, "backend")
from app.core.config import get_settings
url = get_settings().sqlalchemy_url()
print(url.host or "localhost")
print(url.port or 5432)
print(url.database or "dz_investigate")
print(url.username or "investigator")
PY
 )" || fail "Could not read the local database address from application settings."
mapfile -t DB_CONFIG <<< "$DB_CONFIG_RAW"
[[ "${#DB_CONFIG[@]}" -eq 4 ]] || fail "Could not parse the configured local database address."
DB_HOST="${DB_CONFIG[0]}"; DB_PORT="${DB_CONFIG[1]}"; DB_NAME="${DB_CONFIG[2]}"; DB_USER="${DB_CONFIG[3]}"
[[ "$DB_HOST" == localhost || "$DB_HOST" == 127.0.0.1 ]] || fail "The demo database must be local; configured host is not loopback."

database_ready() { pg_isready -t 2 -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME"; }
if ! database_ready >/dev/null; then
  if command -v docker >/dev/null && timeout 5 docker info >/dev/null 2>&1; then
    COMPOSE=(docker compose -f "$ROOT/docker-compose.yml" -f "$ROOT/docker-compose.local.yml")
    running="$(timeout 10 "${COMPOSE[@]}" ps --status running -q database)"
    if [[ -z "$running" ]]; then
      timeout 60 "${COMPOSE[@]}" up -d database
      timeout 10 "${COMPOSE[@]}" ps --status running -q database > "$STATE/docker-db-started"
    fi
  elif command -v pg_lsclusters >/dev/null && command -v sudo >/dev/null; then
    cluster="$(pg_lsclusters --no-header | awk -v port="$DB_PORT" '$3 == port && $4 == "down" {print $1, $2}')"
    if [[ -n "$cluster" && "$cluster" != *$'\n'* ]]; then
      read -r version name <<< "$cluster"
      sudo_args=(-n)
      if [[ -t 0 ]]; then sudo_args=(); fi
      timeout --foreground 30 sudo "${sudo_args[@]}" pg_ctlcluster "$version" "$name" start ||
        fail "Could not start PostgreSQL cluster $version/$name. Check the error above."
      printf '%s %s\n' "$version" "$name" > "$STATE/native-db-started"
    fi
  fi
fi
deadline=$((SECONDS + 40))
until result="$(database_ready 2>&1)"; do
  (( SECONDS < deadline )) || fail "$result. See the PostgreSQL service logs."
  sleep 1
done

stage="PostgreSQL schema readiness"
(cd "$ROOT/backend" && PYTHONPATH=. "$PYTHON" -m alembic -c alembic.ini current --check-heads)

stage="React production build"
printf 'Building the production React frontend...\n'
(cd "$ROOT/frontend" && env VITE_API_BASE_URL= npm run build)
[[ -s "$ROOT/frontend/dist/index.html" ]] || fail "Production build did not produce dist/index.html."
if command -v rg >/dev/null && rg -l 'http://localhost:8000|http://127\.0\.0\.1:8000' "$ROOT/frontend/dist/assets" >/dev/null; then
  fail "Production assets still contain a loopback API URL."
fi

cat > "$STATE/Caddyfile" <<EOF
{
  admin off
  servers {
    trusted_proxies static 127.0.0.1/32 ::1/128
  }
}

http://:8080 {
  bind 127.0.0.1
  encode zstd gzip
  @api path /api/*
  handle @api {
    reverse_proxy 127.0.0.1:8000 {
      header_up Host {http.request.host}
      header_up X-Forwarded-Host {http.request.host}
      # localhost.run terminates public HTTPS and forwards to this loopback listener.
      header_up X-Forwarded-Proto https
    }
  }
  handle {
    root * "$ROOT/frontend/dist"
    try_files {path} /index.html
    file_server
  }
}
EOF
start_service() {
  local name=$1
  shift
  nohup env DZ_DEMO_RUN_ID="$run_id" "$@" >"$LOGS/$name.log" 2>&1 </dev/null 9>&- &
  service_pid=$!
  printf '%s\t%s\t%s\n' "$service_pid" "$name" "$run_id" >> "$PIDS"
}

service_alive() {
  local pid=$1 name=$2 status
  if ! kill -0 "$pid" 2>/dev/null; then
    status=0
    wait "$pid" || status=$?
    tail -n 15 "$LOGS/$name.log" >&2
    fail "$name exited (status $status). See $LOGS/$name.log."
  fi
}

http_ready() {
  local status
  status="$(curl --silent --show-error --fail --connect-timeout 3 --max-time 5 \
    --output /dev/null --write-out '%{http_code}' "$@")" || return
  [[ "$status" == 200 ]] || { printf 'Expected HTTP 200, received %s\n' "$status" >&2; return 1; }
}

loopback_ready() {
  local pid=$1 port=$2 path=$3 listeners
  listeners="$(ss -H -ltnp "src 127.0.0.1 and sport = :$port")" || return
  if [[ "$listeners" != *"pid=$pid,"* ]]; then
    printf 'PID %s is not listening on 127.0.0.1:%s. %s\n' "$pid" "$port" "$listeners" >&2
    return 1
  fi
  http_ready --noproxy '*' "http://127.0.0.1:$port$path"
}

wait_for() {
  local budget=$1 delay=$2 deadline result service pid name
  shift 2
  deadline=$((SECONDS + budget))
  while :; do
    for service in "${services[@]}"; do
      read -r pid name <<< "$service"
      service_alive "$pid" "$name"
    done
    if result="$("$@" 2>&1)"; then
      for service in "${services[@]}"; do
        read -r pid name <<< "$service"
        service_alive "$pid" "$name"
      done
      return
    fi
    if (( SECONDS >= deadline )); then
      for service in "${services[@]}"; do
        read -r pid name <<< "$service"
        printf '\n%s log tail:\n' "$name" >&2
        tail -n 8 "$LOGS/$name.log" >&2
      done
      printf '%s\n' "${result:-No successful response from $*}" >&2
      return 1
    fi
    sleep "$delay"
    if (( delay < 4 )); then delay=$((delay * 2)); fi
  done
}

require_ready() {
  wait_for "$@" || fail "Readiness timed out. See $LOGS."
}

stage="Caddy configuration validation"
# Keep Caddy's autosave and data under this demo's writable state directory.
CADDY=(env XDG_CONFIG_HOME="$STATE/config" XDG_DATA_HOME="$STATE/data" caddy)
"${CADDY[@]}" validate --config "$STATE/Caddyfile" --adapter caddyfile >"$LOGS/caddy-validation.log" 2>&1 ||
  { tail -n 15 "$LOGS/caddy-validation.log" >&2; fail "See $LOGS/caddy-validation.log."; }

stage="Caddy listening on 127.0.0.1:8080"
start_service caddy "${CADDY[@]}" run --config "$STATE/Caddyfile" --adapter caddyfile
services=("$service_pid caddy")
require_ready 20 1 loopback_ready "$service_pid" 8080 /login

caddy_pid=$service_pid

tunnel_url() {
  grep 'tunneled with tls termination' "$LOGS/ssh-tunnel.log" | grep -Eo 'https://[^[:space:]]+' | head -n 1 || true
}
url_ready() {
  local url
  if ! url="$(tunnel_url)" || [[ -z "$url" ]]; then
    printf 'No HTTPS URL in the current localhost.run SSH output.\n' >&2
    tail -n 8 "$LOGS/ssh-tunnel.log" >&2
    return 1
  fi
}
stage="localhost.run SSH tunnel URL"
start_service ssh-tunnel ssh -T -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -R 80:127.0.0.1:8080 nokey@localhost.run
tunnel_pid=$service_pid
services=("$caddy_pid caddy" "$tunnel_pid ssh-tunnel")
require_ready 90 1 url_ready
PUBLIC_URL="$(tunnel_url)"

stage="FastAPI listening on 127.0.0.1:8000"
CORS_ORIGINS="[\"$PUBLIC_URL\",\"http://127.0.0.1:8080\"]"
start_service backend env PYTHONPATH="$ROOT/backend" DZ_COOKIE_SECURE=1 CORS_ORIGINS="$CORS_ORIGINS" \
  "$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  --proxy-headers --forwarded-allow-ips=127.0.0.1
services+=("$service_pid backend")
require_ready 60 1 loopback_ready "$service_pid" 8000 /api/health
stage="FastAPI database health"
require_ready 30 1 http_ready --noproxy '*' http://127.0.0.1:8000/api/health/database

stage="Public HTTPS readiness"
public_ready() {
  http_ready "$PUBLIC_URL/login" &&
    http_ready "$PUBLIC_URL/api/health" &&
    http_ready "$PUBLIC_URL/api/health/database"
}
require_ready 90 1 public_ready

stage="Public authentication verification"
"$PYTHON" "$ROOT/scripts/verify_demo.py" "$PUBLIC_URL" --auth-only ||
  fail "See the verification error above and $LOGS/backend.log."
printf '%s\n' "$PUBLIC_URL" > "$STATE/public_url"
flock -u 9
printf '\nDZ-INVESTIGATE AI — DEMO READY\n\nFrontend: Running\nBackend: Running\nPostgreSQL: Connected\nPublic HTTPS URL: %s\n\nKeep this WSL terminal and the computer awake during the demonstration.\nLogs: %s\nStop with: bash stop_demo.sh\n' "$PUBLIC_URL" "$LOGS"
stage="Running"
current_run() { [[ "$(cat "$STATE/run-id" 2>/dev/null)" == "$run_id" ]]; }
while current_run; do
  for service in "${services[@]}"; do
    read -r pid name <<< "$service"
    current_run || exit 0
    service_alive "$pid" "$name"
  done
  sleep 5
done
