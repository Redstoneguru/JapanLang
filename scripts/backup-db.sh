#!/usr/bin/env bash
# Back up the production Postgres database (docker-compose.prod.yml).
#
#   scripts/backup-db.sh
#
# Writes $BACKUP_DIR/japanlang_<date>_<time>.dump (Postgres custom format,
# already compressed) and deletes backups older than $KEEP_DAYS days.
# Defaults: BACKUP_DIR=~/backups/japanlang, KEEP_DAYS=14.
#
# Nightly at 3:15 via `crontab -e`:
#   15 3 * * * $HOME/JapanLang/scripts/backup-db.sh >> $HOME/backups/japanlang/backup.log 2>&1
#
# Restore:
#   docker compose -f docker-compose.prod.yml stop web
#   docker compose -f docker-compose.prod.yml exec -T db \
#     pg_restore -U japanlang -d japanlang --clean --if-exists < path/to/file.dump
#   docker compose -f docker-compose.prod.yml start web
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups/japanlang}"
KEEP_DAYS="${KEEP_DAYS:-14}"
FILE="$BACKUP_DIR/japanlang_$(date +%F_%H%M).dump"

mkdir -p "$BACKUP_DIR"
cd "$APP_DIR"

# Dump to a temp file first so a failed run never looks like a good backup.
trap 'rm -f "$FILE.tmp"' EXIT
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U japanlang -d japanlang -Fc > "$FILE.tmp"
mv "$FILE.tmp" "$FILE"

find "$BACKUP_DIR" -name 'japanlang_*.dump' -mtime +"$KEEP_DAYS" -delete
echo "$(date '+%F %T') backup ok: $FILE ($(du -h "$FILE" | cut -f1))"
