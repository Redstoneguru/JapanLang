#!/usr/bin/env bash
# Keeps the "backup" service running: one backup a day at $BACKUP_AT (default 03:15, in $TZ).
# A failed backup is logged and retried the next night; the loop never stops.
set -uo pipefail

BACKUP_AT="${BACKUP_AT:-03:15}"

seconds_until_next_run() {
  local now next
  now=$(date +%s)
  next=$(date -d "today $BACKUP_AT" +%s)
  (( next <= now )) && next=$(date -d "tomorrow $BACKUP_AT" +%s)
  echo $(( next - now ))
}

echo "$(date '+%F %T') backup service started: daily at $BACKUP_AT ($(date +%Z)), keeping ${KEEP_DAYS:-14} days"
while true; do
  sleep "$(seconds_until_next_run)"
  bash /scripts/backup-now.sh || echo "$(date '+%F %T') ERROR: backup failed"
  sleep 61  # past this minute, so the same time isn't picked again
done
