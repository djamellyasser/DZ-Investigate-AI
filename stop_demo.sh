#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE="$ROOT/.demo"
PIDS="$STATE/pids.tsv"
QUIET="${1:-}"
log() { [[ "$QUIET" == --quiet ]] || printf '%s\n' "$*"; }

[[ -d "$STATE" ]] || exit 0
exec 9>"$STATE/lock"
flock -w 10 9 || { printf 'Demo startup or shutdown is in progress.\n' >&2; exit 1; }
run_id="$(cat "$STATE/run-id" 2>/dev/null || true)"
[[ -z "${2:-}" || "$2" == "$run_id" ]] || exit 0
rm -f "$STATE/run-id" "$STATE/public_url"

owned_process() {
  [[ "$1" =~ ^[1-9][0-9]*$ && "$2" =~ ^[0-9a-f-]{36}$ ]] &&
    grep -zFxq -- "DZ_DEMO_RUN_ID=$2" "/proc/$1/environ" 2>/dev/null
}

if [[ -f "$PIDS" ]]; then
  while IFS=$'\t' read -r pid name token; do
    [[ "$token" == "$run_id" ]] && owned_process "$pid" "$token" || continue
    if kill -TERM "$pid" 2>/dev/null; then
      log "Sent SIGTERM to demo-owned $name ($pid)."
    fi
  done < "$PIDS"
  deadline=$((SECONDS + 10))
  while IFS=$'\t' read -r pid name token; do
    while [[ "$token" == "$run_id" ]] && owned_process "$pid" "$token"; do
      if (( SECONDS >= deadline )); then
        printf 'Demo-owned %s (%s) is still running. Retry bash stop_demo.sh.\n' "$name" "$pid" >&2
        printf '%s\n' "$run_id" > "$STATE/run-id"
        exit 1
      fi
      sleep 0.2
    done
  done < "$PIDS"
  rm -f "$PIDS"
fi

if [[ -s "$STATE/docker-db-started" ]]; then
  read -r container < "$STATE/docker-db-started"
  if [[ "$container" =~ ^[0-9a-f]{12,64}$ ]]; then
    timeout 20 docker stop "$container" >/dev/null ||
      { printf 'Could not stop demo PostgreSQL container %s.\n' "$container" >&2; exit 1; }
  fi
fi
if [[ -s "$STATE/native-db-started" ]]; then
  read -r version name < "$STATE/native-db-started"
  sudo_args=(-n)
  if [[ -t 0 ]]; then sudo_args=(); fi
  timeout --foreground 20 sudo "${sudo_args[@]}" pg_ctlcluster "$version" "$name" stop >/dev/null ||
    { printf 'Could not stop demo PostgreSQL cluster %s/%s.\n' "$version" "$name" >&2; exit 1; }
fi
rm -f "$STATE/docker-db-started" "$STATE/native-db-started" "$STATE/Caddyfile"
log "Demo processes stopped. Logs remain in $STATE/logs."
