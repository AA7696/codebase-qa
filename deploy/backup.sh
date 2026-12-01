#!/usr/bin/env bash
# Daily database backup (Step 8.7e). Keeps the last 7 days in ~/backups on the server.
# Copying them off the server is still to be decided (see deploy/README.md).
#
#   bash deploy/backup.sh                     # run once
#   crontab -e  ->  15 3 * * * cd ~/codebase-qa && bash deploy/backup.sh >> ~/backups/backup.log 2>&1
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS="${KEEP_DAYS:-7}"
COMPOSE="docker compose -f docker-compose.yml${COMPOSE_EXTRA:-}"
mkdir -p "$BACKUP_DIR"

file="$BACKUP_DIR/codebase_qa-$(date -u +%Y-%m-%dT%H%MZ).dump"
# Custom format: compressed, and pg_restore can restore all of it or single tables.
$COMPOSE exec -T db pg_dump -U app -d codebase_qa --format=custom > "$file.partial"
mv "$file.partial" "$file"
echo "$(date -u +%FT%TZ) wrote $file ($(du -h "$file" | cut -f1))"

find "$BACKUP_DIR" -name 'codebase_qa-*.dump' -mtime +"$KEEP_DAYS" -print -delete
