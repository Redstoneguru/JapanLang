#!/usr/bin/env bash
# Back up the production Postgres database now (docker-compose.prod.yml).
#
#   scripts/backup-db.sh
#
# The "backup" service already does this nightly on its own; this runs one
# extra backup right away (deploy.sh calls it before every deploy). Files go
# to $BACKUP_DIR (default ~/backups/japanlang), and those older than
# $KEEP_DAYS days (default 14) are deleted. See scripts/backup-now.sh.
#
# Restore:
#   docker compose -f docker-compose.prod.yml stop web web2 scheduler
#   docker compose -f docker-compose.prod.yml exec -T db \
#     pg_restore -U japanlang -d japanlang --clean --if-exists < path/to/file.dump
#   docker compose -f docker-compose.prod.yml start web web2 scheduler
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"
docker compose -f docker-compose.prod.yml up -d db
docker compose -f docker-compose.prod.yml run --rm --no-deps backup bash /scripts/backup-now.sh
