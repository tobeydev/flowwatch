#!/usr/bin/env bash
# Daily FlowWatch refresh, intended to run from a systemd user timer
# (see deploy/systemd/ and scripts/install_schedule.sh).
#
# Steps:
#   1. wait until the Envio indexer has caught up to chain head
#   2. refresh token prices, Ethena TVL, Uniswap V3 TVL
#   3. rebuild derived flow tables/views (done by refresh_token_prices.sh)
#   4. replace the hosted Postgres snapshot, if credentials are configured
#
# Hosted credentials are read from ~/.config/flowwatch/hosted.env:
#   DATABASE_URL='postgresql://...?sslmode=require'
# Without that file the local refresh still runs and the hosted sync is skipped.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENVIO_DIR="$ROOT_DIR/envio_extraction"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/flowwatch"
HOSTED_ENV="${FLOWWATCH_HOSTED_ENV:-$HOME/.config/flowwatch/hosted.env}"
METRICS_URL="${FLOWWATCH_METRICS_URL:-http://127.0.0.1:9898/metrics}"
HEAD_TIMEOUT_SECONDS="${FLOWWATCH_HEAD_TIMEOUT_SECONDS:-1800}"

mkdir -p "$STATE_DIR"
LOG_FILE="$STATE_DIR/refresh.log"
if [[ -f "$LOG_FILE" ]] && (( $(stat -c %s "$LOG_FILE") > 5 * 1024 * 1024 )); then
  mv "$LOG_FILE" "$LOG_FILE.1"
fi

exec >>"$LOG_FILE" 2>&1
echo
echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') flowwatch daily refresh start ===="

wait_for_indexer_head() {
  local deadline=$((SECONDS + HEAD_TIMEOUT_SECONDS))
  local saw_metrics=0
  while ((SECONDS < deadline)); do
    local metrics
    if metrics="$(curl -fsS --max-time 5 "$METRICS_URL" 2>/dev/null)"; then
      saw_metrics=1
      if grep -q '^hyperindex_synced_to_head 1$' <<<"$metrics"; then
        echo "[refresh] indexer is synced to head"
        return 0
      fi
    fi
    sleep 15
  done
  if ((saw_metrics == 0)); then
    echo "[refresh] ERROR: indexer metrics endpoint not reachable at $METRICS_URL" >&2
    echo "[refresh] start it with: systemctl --user start flowwatch-indexer" >&2
  else
    echo "[refresh] ERROR: indexer did not reach chain head within ${HEAD_TIMEOUT_SECONDS}s" >&2
  fi
  return 1
}

# A flaky upstream (DNS/API) must not abort the hosted sync: retry each step,
# then continue with cached data if it still fails. The scripts themselves fall
# back to cached prices/TVL where possible and log a clear warning.
run_step() {
  local label="$1"
  shift
  local attempt=1
  while (( attempt <= 3 )); do
    echo "[refresh] $label (attempt $attempt/3)"
    if "$@"; then
      return 0
    fi
    echo "[refresh] WARN: $label failed (attempt $attempt/3)" >&2
    if (( attempt == 3 )); then
      break
    fi
    sleep 120
    attempt=$((attempt + 1))
  done
  echo "[refresh] ERROR: $label failed after 3 attempts; continuing with cached data" >&2
  return 0
}

wait_for_indexer_head

run_step "token prices" env LOG_FILE="$STATE_DIR/token_prices_refresh.log" \
  "$ENVIO_DIR/scripts/refresh_token_prices.sh"

run_step "ethena tvl" env LOG_FILE="$STATE_DIR/ethena_tvl_refresh.log" \
  "$ENVIO_DIR/scripts/refresh_ethena_tvl.sh"

run_step "uniswap v3 tvl" env LOG_FILE="$STATE_DIR/uniswap_v3_tvl_refresh.log" \
  "$ENVIO_DIR/scripts/refresh_uniswap_v3_tvl.sh"

if [[ -f "$HOSTED_ENV" ]]; then
  # shellcheck disable=SC1090
  set -a
  source "$HOSTED_ENV"
  set +a
  if [[ -n "${DATABASE_URL:-}" ]]; then
    echo "[refresh] syncing hosted database"
    "$ROOT_DIR/scripts/sync_hosted_db.sh"
  else
    echo "[refresh] WARN: $HOSTED_ENV does not define DATABASE_URL; skipping hosted sync"
  fi
else
  echo "[refresh] no hosted credentials at $HOSTED_ENV; skipping hosted sync"
fi

echo "[refresh] local snapshot"
docker exec envio-postgres psql -U postgres -d envio-dev -c \
  "select max(date) as net_flows_max_date, count(*) as rows from public.flowwatch_daily_net_flows_usd;"

echo "==== $(date -u '+%Y-%m-%dT%H:%M:%SZ') flowwatch daily refresh done ===="
