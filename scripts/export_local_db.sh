#!/usr/bin/env bash
# Export the local Envio Postgres database (public schema) for restoring into a
# hosted Postgres (e.g. Render). Produces a gzip-compressed plain SQL dump.
#
# Usage:
#   ./scripts/export_local_db.sh [output.sql.gz]
#
# Env overrides:
#   ENVIO_PG_CONTAINER (default: envio-postgres)
#   ENVIO_PG_DB        (default: envio-dev)
#   ENVIO_PG_USER      (default: postgres)

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT_DIR/flowwatch_public.sql.gz}"

CONTAINER="${ENVIO_PG_CONTAINER:-envio-postgres}"
DB="${ENVIO_PG_DB:-envio-dev}"
DB_USER="${ENVIO_PG_USER:-postgres}"

if ! docker inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Container '$CONTAINER' not found. Start Envio/Postgres first." >&2
  exit 1
fi

echo "[export] dumping $CONTAINER:$DB (schema public) -> $OUT"
docker exec "$CONTAINER" pg_dump \
  -U "$DB_USER" \
  -d "$DB" \
  --schema=public \
  --no-owner \
  --no-privileges \
  | gzip > "$OUT"

echo "[export] done:"
ls -lh "$OUT"
echo
echo "Next: load into the hosted DB with:"
echo "  DATABASE_URL='postgresql://...' ./scripts/load_remote_db.sh '$OUT'"
