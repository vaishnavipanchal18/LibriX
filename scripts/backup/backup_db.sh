#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
mkdir -p "${BACKUP_DIR}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/librix_pg_${STAMP}.dump"

echo "Creating PostgreSQL backup -> ${OUT_FILE}"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-librix}" -Fc "${POSTGRES_DB:-librix}" > "${OUT_FILE}"
echo "Backup complete: $(ls -lh "${OUT_FILE}")"
