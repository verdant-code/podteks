#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR=/root/podteks
BACKUP_DIR=/var/backups/podteks
ENV_FILE="$PROJECT_DIR/.env.production"

if [[ ! -r "$ENV_FILE" ]]; then
  echo "Missing production environment file" >&2
  exit 1
fi
mkdir -p "$BACKUP_DIR"
filename="$BACKUP_DIR/podteks-$(date +%F-%H%M%S).sql.gz"

cd "$PROJECT_DIR"
PODTEKS_ENV_FILE="$ENV_FILE" docker compose --project-name podteks --env-file "$ENV_FILE" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$filename"
chmod 600 "$filename"
find "$BACKUP_DIR" -type f -name 'podteks-*.sql.gz' -mtime +14 -delete
echo "Backup written to $filename"
