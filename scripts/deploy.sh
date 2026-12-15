#!/usr/bin/env bash
# Update the production server with no downtime.
#
#   scripts/deploy.sh
#
# 1. Pull the latest code from GitHub.
# 2. Back up the database.
# 3. Build the new image while the old app keeps serving.
# 4. Run migrations once.
# 5. Restart web, wait until it answers, then restart web2.
# 6. Restart the scheduler and backup services on the new code.
#    Apache sends traffic to whichever copy is up, so the site never goes down.
#    If the new version doesn't come up, the script stops and the other copy
#    keeps serving the old version.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE=(docker compose -f docker-compose.prod.yml)
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-90}"
SKIP_PULL="${SKIP_PULL:-false}"

log() { echo "$(date '+%F %T') $*"; }

pull_code() {
  [[ "$SKIP_PULL" == "true" ]] && return
  log "Pulling latest code"
  git pull --ff-only
}

site_host() {
  grep -E '^DJANGO_ALLOWED_HOSTS=' .env | cut -d= -f2- | cut -d, -f1 | tr -d ' "'\'
}

is_healthy() {
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 \
    -H "Host: $(site_host)" -H "X-Forwarded-Proto: https" \
    "http://127.0.0.1:$1/login/" || true)
  [[ "$code" == "200" ]]
}

wait_healthy() {
  local port="$1" waited=0
  until is_healthy "$port"; do
    (( waited >= HEALTH_TIMEOUT )) && return 1
    sleep 2; waited=$((waited + 2))
  done
}

restart_copy() {
  local service="$1" port="$2"
  log "Restarting $service (port $port)"
  "${COMPOSE[@]}" up -d --no-deps --force-recreate "$service"
  if ! wait_healthy "$port"; then
    log "ERROR: $service did not come up. Logs: ${COMPOSE[*]} logs --tail=60 $service"
    exit 1
  fi
  log "$service is up"
}

main() {
  cd "$APP_DIR"
  pull_code
  log "Backing up database"; scripts/backup-db.sh
  log "Building new image"; "${COMPOSE[@]}" build web
  "${COMPOSE[@]}" up -d db redis
  log "Running migrations"; "${COMPOSE[@]}" run --rm --no-deps web python manage.py migrate --noinput
  restart_copy web 8091
  restart_copy web2 8092
  log "Restarting scheduler and backup"; "${COMPOSE[@]}" up -d --no-deps --force-recreate scheduler backup
  docker image prune -f > /dev/null
  log "Deploy finished: $(git log --oneline -1)"
}

main "$@"
