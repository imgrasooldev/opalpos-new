#!/usr/bin/env bash
# Nightly database backup (cron, set up by server-setup.sh). Keeps BACKUP_KEEP_DAYS (14) days in
# /opt/opalpos/backups, and copies each file off the server when an rclone remote named "backup"
# exists (e.g. OVH Object Storage).
#
# Restore:  gunzip -c backups/<file>.sql.gz | docker compose -f docker-compose.server.yml exec -T db \
#             psql -U opalpos -d opalpos
set -euo pipefail

cd "$(dirname "$0")"
# Read one value from .env (not sourced: values like "OpalPOS <no-reply@...>" are not shell-safe).
env_get() { grep -E "^$1=" .env | tail -1 | cut -d= -f2-; }
POSTGRES_USER=$(env_get POSTGRES_USER)
POSTGRES_DB=$(env_get POSTGRES_DB)
BACKUP_KEEP_DAYS=$(env_get BACKUP_KEEP_DAYS)
BACKUP_BUCKET=$(env_get BACKUP_BUCKET)

mkdir -p backups
file="backups/opalpos-$(date -u +%Y%m%d-%H%M%S).sql.gz"
docker compose -f docker-compose.server.yml exec -T db \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --clean --if-exists | gzip >"$file.tmp"
mv "$file.tmp" "$file"

find backups -name 'opalpos-*.sql.gz' -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete

if command -v rclone >/dev/null && rclone listremotes | grep -q '^backup:$'; then
  rclone copy "$file" "backup:${BACKUP_BUCKET:-opalpos-backups}/"
fi

echo "$(date -u +%FT%TZ) backup ok $file $(du -h "$file" | cut -f1)"
