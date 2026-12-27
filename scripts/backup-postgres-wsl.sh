#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
backup_directory="${1:-$repository_root/backups}"
container_archive_path="/tmp/krikbuzz-postgres-backup.dump"
timestamp="$(date -u +%Y%m%d-%H%M%SZ)"
archive_path="$backup_directory/krikbuzz-postgres-$timestamp.dump"

mkdir -p "$backup_directory"
cd "$repository_root"

cleanup() {
    docker compose exec -T postgres rm -f "$container_archive_path" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker compose exec -T postgres sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/krikbuzz-postgres-backup.dump && test -s /tmp/krikbuzz-postgres-backup.dump'
docker compose cp "postgres:$container_archive_path" "$archive_path"
test -s "$archive_path"
docker compose exec -T postgres pg_restore --list "$container_archive_path" >/dev/null

printf 'Created and verified PostgreSQL backup: %s\n' "$archive_path"
