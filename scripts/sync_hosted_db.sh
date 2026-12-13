#!/usr/bin/env bash
# Refresh a hosted FlowWatch Postgres from the local Envio database.
#
# WARNING: this replaces the hosted `public` schema. The API will briefly
# return errors while the dump is being restored.
#
# Usage:
#   DATABASE_URL='postgresql://...?sslmode=require' ./scripts/sync_hosted_db.sh
#
# Run the local pipeline first so the local DB is current:
#   1. Envio indexer running / caught up (envio_extraction: pnpm dev)
#   2. ./envio_extraction/scripts/refresh_token_prices.sh
#   3. ./envio_extraction/scripts/refresh_ethena_tvl.sh
#   4. ./envio_extraction/scripts/refresh_uniswap_v3_tvl.sh

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT_DIR/flowwatch_public.sql.gz}"

if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "Set DATABASE_URL to the hosted Postgres connection string." >&2
  echo "Tip: Render external URLs need :5432 and ?sslmode=require" >&2
  exit 1
fi

"$ROOT_DIR/scripts/export_local_db.sh" "$OUT"

REPLACE_SCHEMA=1 DATABASE_URL="$DATABASE_URL" \
  "$ROOT_DIR/scripts/load_remote_db.sh" "$OUT"

echo
echo "[sync] hosted database refreshed."
echo "Check: https://<your-api>/flows/protocol?protocol=all&limit=1"
