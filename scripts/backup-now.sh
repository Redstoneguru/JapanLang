#!/usr/bin/env bash
# One database backup, run inside the "backup" service (postgres image, so pg_dump matches the server).
# Connection comes from PGHOST, PGUSER, PGDATABASE and PGPASSWORD; files go to /backups.
#
# Writes /backups/japanlang_<date>_<time>.dump (Postgres custom format, already
# compressed) and deletes backups older than $KEEP_DAYS days (default 14).
set -euo pipefail

BACKUP_DIR=/backups
KEEP_DAYS="${KEEP_DAYS:-14}"
FILE="$BACKUP_DIR/japanlang_$(date +%F_%H%M).dump"

# Dump to a temp file first so a failed run never looks like a good backup.
trap 'rm -f "$FILE.tmp"' EXIT
pg_dump -Fc > "$FILE.tmp"
mv "$FILE.tmp" "$FILE"

find "$BACKUP_DIR" -name 'japanlang_*.dump' -mtime +"$KEEP_DAYS" -delete
echo "$(date '+%F %T') backup ok: $FILE ($(du -h "$FILE" | cut -f1))"
