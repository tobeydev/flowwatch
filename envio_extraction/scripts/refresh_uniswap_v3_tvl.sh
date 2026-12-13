#!/usr/bin/env bash
set -euo pipefail

cd /home/tobey/flowwatch/envio_extraction

NODE_BIN="${NODE_BIN:-/home/tobey/.local/share/fnm/node-versions/v26.14.0/installation/bin/node}"
DOCKER_BIN="${DOCKER_BIN:-/usr/bin/docker}"
LOG_FILE="${LOG_FILE:-/tmp/opencode/uniswap_v3_tvl_refresh.log}"

mkdir -p "$(dirname "$LOG_FILE")"
{
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') uniswap v3 eth tvl refresh start ===="
  "$NODE_BIN" scripts/extract_uniswap_v3_tvl.mjs

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev <<'SQL'
CREATE TABLE IF NOT EXISTS public.uniswap_v3_ethereum_daily_tvl_usd (
  date date NOT NULL PRIMARY KEY,
  protocol text NOT NULL,
  chain text NOT NULL,
  tvl_usd numeric NOT NULL,
  source text NOT NULL
);
TRUNCATE TABLE public.uniswap_v3_ethereum_daily_tvl_usd;
SQL

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "\copy public.uniswap_v3_ethereum_daily_tvl_usd(date,protocol,chain,tvl_usd,source) FROM STDIN WITH (FORMAT csv, HEADER true)" \
    < uniswap_v3_ethereum_daily_tvl.csv

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "SELECT COUNT(*) rows, MIN(date) min_date, MAX(date) max_date FROM public.uniswap_v3_ethereum_daily_tvl_usd;"
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') uniswap v3 eth tvl refresh done ===="
} >> "$LOG_FILE" 2>&1
