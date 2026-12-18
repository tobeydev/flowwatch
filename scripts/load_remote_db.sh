#!/usr/bin/env bash
# Restore a FlowWatch SQL dump into a hosted Postgres database.
#
# Usage:
#   DATABASE_URL='postgresql://user:pass@host:5432/flowwatch?sslmode=require' \
#     ./scripts/load_remote_db.sh [dump.sql.gz]
#
# The dump is produced by scripts/export_local_db.sh.
# Requires either a local `psql` client, or the local envio-postgres container.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IN="${1:-$ROOT_DIR/flowwatch_public.sql.gz}"

if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "Set DATABASE_URL to the hosted Postgres connection string." >&2
  echo "Tip: Render external URLs need ?sslmode=require" >&2
  exit 1
fi
if [[ ! -f "$IN" ]]; then
  echo "Dump file not found: $IN" >&2
  exit 1
fi

run_psql() {
  if command -v psql >/dev/null 2>&1; then
    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 "$@"
  else
    # Fall back to the Postgres client inside the local Envio container.
    docker exec -i envio-postgres psql "$DATABASE_URL" -v ON_ERROR_STOP=1 "$@"
  fi
}

if [[ "${REPLACE_SCHEMA:-0}" == "1" ]]; then
  # Destructive: use when refreshing an existing hosted database with a full dump.
  echo "[load] replacing hosted public schema (REPLACE_SCHEMA=1)"
  run_psql -c "DROP SCHEMA IF EXISTS public CASCADE;"
  run_psql -c "CREATE SCHEMA public;"
fi

echo "[load] restoring $IN -> hosted Postgres"
# Filter dump-version/psql-version artifacts that break restores:
#   - pg_dump 17+ writes SET transaction_timeout (unknown to Postgres <=16)
#   - pg_dump 18 writes \restrict/\unrestrict (unknown to older psql clients)
#   - a fresh database already has the public schema
gunzip -c "$IN" \
  | sed \
      -e '/^SET transaction_timeout = /d' \
      -e '/^\\restrict /d' \
      -e '/^\\unrestrict /d' \
      -e '/^CREATE SCHEMA public;$/d' \
  | if command -v psql >/dev/null 2>&1; then
      psql "$DATABASE_URL" -v ON_ERROR_STOP=1
    else
      docker exec -i envio-postgres psql "$DATABASE_URL" -v ON_ERROR_STOP=1
    fi

# Optional read-only role for MCP/analytics consumers. The hosted schema is
# dropped and recreated on a full refresh, so object grants must be re-applied
# after every restore (see 04_mcp_server/README.md).
if [[ -n "${FLOWWATCH_READONLY_ROLE:-}" ]]; then
  ROLE="$FLOWWATCH_READONLY_ROLE"
  if [[ ! "$ROLE" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
    echo "[load] WARN: invalid FLOWWATCH_READONLY_ROLE '$ROLE'; skipping grants" >&2
  else
    role_exists="$(run_psql -tAc "SELECT 1 FROM pg_roles WHERE rolname = '$ROLE'" 2>/dev/null | tr -d '[:space:]' || true)"
    if [[ "$role_exists" == "1" ]]; then
      echo "[load] granting SELECT to read-only role $ROLE"
      run_psql -q -c "GRANT USAGE ON SCHEMA public TO \"$ROLE\";"
      run_psql -q -c "GRANT SELECT ON ALL TABLES IN SCHEMA public TO \"$ROLE\";"
      run_psql -q -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO \"$ROLE\";"
    else
      echo "[load] WARN: role '$ROLE' does not exist; skipping grants" >&2
    fi
  fi
fi

echo "[load] verifying row counts"
run_psql -c "
  SELECT 'Uniswap_V3_mint' AS object, COUNT(*) FROM public.\"Uniswap_V3_mint\"
  UNION ALL SELECT 'Uniswap_V3_burn', COUNT(*) FROM public.\"Uniswap_V3_burn\"
  UNION ALL SELECT 'Ethena_usde_Transfer', COUNT(*) FROM public.\"Ethena_usde_Transfer\"
  UNION ALL SELECT 'Ethena_usdtb_Transfer', COUNT(*) FROM public.\"Ethena_usdtb_Transfer\"
  UNION ALL SELECT 'token_prices', COUNT(*) FROM public.token_prices
  UNION ALL SELECT 'flowwatch_daily_net_flows_usd', COUNT(*) FROM public.flowwatch_daily_net_flows_usd;
"

echo "[load] done."
