#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Usage: $0 <path-to-dump-file>"
  exit 1
fi

DUMP_FILE="$1"
echo "Restoring PostgreSQL from ${DUMP_FILE}..."
cat "${DUMP_FILE}" | docker compose exec -T postgres pg_restore -U "${POSTGRES_USER:-librix}" -d "${POSTGRES_DB:-librix}" --clean --if-exists
echo "Restore complete."
