#!/usr/bin/env bash
set -euo pipefail

cd /home/tobey/flowwatch/envio_extraction

NODE_BIN="${NODE_BIN:-/home/tobey/.local/share/fnm/node-versions/v26.14.0/installation/bin/node}"
DOCKER_BIN="${DOCKER_BIN:-/usr/bin/docker}"
LOG_FILE="${LOG_FILE:-/tmp/opencode/token_prices_refresh.log}"

mkdir -p "$(dirname "$LOG_FILE")"
{
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') token_prices refresh start ===="
  "$NODE_BIN" scripts/extract_token_prices.mjs

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev <<'SQL'
CREATE TABLE IF NOT EXISTS public.token_prices (
  date date NOT NULL,
  address text NOT NULL,
  symbol text NOT NULL,
  price numeric NOT NULL,
  PRIMARY KEY (date, address)
);
TRUNCATE TABLE public.token_prices;
SQL

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "\copy public.token_prices(date,address,symbol,price) FROM STDIN WITH (FORMAT csv, HEADER true)" \
    < token_prices.csv

  # Rebuild derived USD flow tables after price refresh.
  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev < scripts/refresh_flow_tables.sql

  # refresh_flow_tables.sql drops the metric views; recreate them so the API
  # does not lose flowwatch_daily_net_flows_usd after a scheduled refresh.
  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev < scripts/create_flowwatch_metrics_views.sql

  "$DOCKER_BIN" exec -i envio-postgres psql -U postgres -d envio-dev \
    -c "SELECT symbol, COUNT(*) rows, MAX(date) max_date FROM public.token_prices GROUP BY symbol ORDER BY symbol;"
  echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') token_prices refresh done ===="
} >> "$LOG_FILE" 2>&1
