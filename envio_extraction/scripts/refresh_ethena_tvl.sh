#!/usr/bin/env bash
set -euo pipefail

cd /home/tobey/flowwatch/envio_extraction

NODE_BIN="${NODE_BIN:-/home/tobey/.local/share/fnm/node-versions/v26.14.0/installation/bin/node}"
DOCKER_BIN="${DOCKER_BIN:-/usr/bin/docker}"
LOG_FILE="${LOG_FILE:-/tmp/opencode/ethena_tvl_refresh.log}"

mkdir -p "$(dirname "$LOG_FILE")"
{
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') ethena tvl refresh start ===="
  "$NODE_BIN" scripts/extract_ethena_tvl.mjs

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev <<'SQL'
CREATE TABLE IF NOT EXISTS public.ethena_daily_tvl_usd (
  date date NOT NULL PRIMARY KEY,
  protocol text NOT NULL,
  tvl_usd numeric NOT NULL,
  source text NOT NULL
);
TRUNCATE TABLE public.ethena_daily_tvl_usd;
SQL

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "\copy public.ethena_daily_tvl_usd(date,protocol,tvl_usd,source) FROM STDIN WITH (FORMAT csv, HEADER true)" \
    < ethena_daily_tvl.csv

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "SELECT COUNT(*) rows, MIN(date) min_date, MAX(date) max_date FROM public.ethena_daily_tvl_usd;"
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') ethena tvl refresh done ===="
} >> "$LOG_FILE" 2>&1
