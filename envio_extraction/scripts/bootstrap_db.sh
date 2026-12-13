#!/usr/bin/env bash
set -euo pipefail

# Rebuilds FlowWatch manual analytics objects in the local Envio Postgres DB.
# Use this after `envio dev --restart` (or any local DB reset) once Envio has
# created its indexed tables (Uniswap_V3_*, Ethena_*_Transfer, etc.).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT_DIR"

PG_CONTAINER="${PG_CONTAINER:-envio-postgres}"
PG_USER="${PG_USER:-postgres}"
PG_DB="${PG_DB:-envio-dev}"

psql_exec() {
  docker exec -i "$PG_CONTAINER" psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DB" "$@"
}

require_file() {
  if [[ ! -f "$1" ]]; then
    echo "Missing required file: $1" >&2
    exit 1
  fi
}

echo "[bootstrap] checking container '${PG_CONTAINER}'..."
docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$PG_DB" -c "SELECT 1;" >/dev/null

require_file "token_prices.csv"
require_file "ethena_daily_tvl.csv"
require_file "uniswap_v3_ethereum_daily_tvl.csv"
require_file "scripts/refresh_flow_tables.sql"
require_file "scripts/create_flowwatch_metrics_views.sql"

echo "[bootstrap] loading token_prices from CSV..."
psql_exec <<'SQL'
CREATE TABLE IF NOT EXISTS public.token_prices (
  date date NOT NULL,
  address text NOT NULL,
  symbol text NOT NULL,
  price numeric NOT NULL,
  PRIMARY KEY (date, address)
);
TRUNCATE TABLE public.token_prices;
SQL
psql_exec -c "\copy public.token_prices(date,address,symbol,price) FROM STDIN WITH (FORMAT csv, HEADER true)" < token_prices.csv

echo "[bootstrap] restoring ethena_daily_tvl_usd from CSV..."
psql_exec <<'SQL'
CREATE TABLE IF NOT EXISTS public.ethena_daily_tvl_usd (
  date date NOT NULL PRIMARY KEY,
  protocol text NOT NULL,
  tvl_usd numeric NOT NULL,
  source text NOT NULL
);
TRUNCATE TABLE public.ethena_daily_tvl_usd;
SQL
psql_exec -c "\copy public.ethena_daily_tvl_usd(date,protocol,tvl_usd,source) FROM STDIN WITH (FORMAT csv, HEADER true)" < ethena_daily_tvl.csv

echo "[bootstrap] restoring uniswap_v3_ethereum_daily_tvl_usd from CSV..."
psql_exec <<'SQL'
CREATE TABLE IF NOT EXISTS public.uniswap_v3_ethereum_daily_tvl_usd (
  date date NOT NULL PRIMARY KEY,
  protocol text NOT NULL,
  chain text NOT NULL,
  tvl_usd numeric NOT NULL,
  source text NOT NULL
);
TRUNCATE TABLE public.uniswap_v3_ethereum_daily_tvl_usd;
SQL
psql_exec -c "\copy public.uniswap_v3_ethereum_daily_tvl_usd(date,protocol,chain,tvl_usd,source) FROM STDIN WITH (FORMAT csv, HEADER true)" < uniswap_v3_ethereum_daily_tvl.csv

echo "[bootstrap] rebuilding flow tables..."
psql_exec < scripts/refresh_flow_tables.sql

echo "[bootstrap] creating/replacing metric views..."
psql_exec < scripts/create_flowwatch_metrics_views.sql

echo "[bootstrap] verification:"
psql_exec <<'SQL'
SELECT 'token_prices' AS object, COUNT(*)::text AS rows FROM public.token_prices
UNION ALL SELECT 'ethena_daily_tvl_usd', COUNT(*)::text FROM public.ethena_daily_tvl_usd
UNION ALL SELECT 'uniswap_v3_ethereum_daily_tvl_usd', COUNT(*)::text FROM public.uniswap_v3_ethereum_daily_tvl_usd
UNION ALL SELECT 'uniswap_v3_daily_inflow_usd', COUNT(*)::text FROM public.uniswap_v3_daily_inflow_usd
UNION ALL SELECT 'uniswap_v3_daily_outflow_usd', COUNT(*)::text FROM public.uniswap_v3_daily_outflow_usd
UNION ALL SELECT 'Ethena_usde_Inflow', COUNT(*)::text FROM public."Ethena_usde_Inflow"
UNION ALL SELECT 'Ethena_usde_Outflow', COUNT(*)::text FROM public."Ethena_usde_Outflow"
UNION ALL SELECT 'Ethena_usdtb_Inflow', COUNT(*)::text FROM public."Ethena_usdtb_Inflow"
UNION ALL SELECT 'Ethena_usdtb_Outflow', COUNT(*)::text FROM public."Ethena_usdtb_Outflow"
ORDER BY 1;
SQL

echo "[bootstrap] done."
