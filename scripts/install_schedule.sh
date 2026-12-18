#!/usr/bin/env bash
# Install the FlowWatch systemd user timer that keeps the local database current
# and re-syncs the hosted Postgres snapshot.
#
# Usage:
#   ./scripts/install_schedule.sh ['postgresql://...?sslmode=require']
#
# The optional argument (or $DATABASE_URL) is written to
# ~/.config/flowwatch/hosted.env with 0600 permissions so the daily job can
# refresh the hosted database. Without it, only the local refresh runs.
#
# Uninstall:
#   systemctl --user disable --now flowwatch-refresh.timer flowwatch-keepalive.timer flowwatch-indexer.service

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
HOSTED_ENV="${FLOWWATCH_HOSTED_ENV:-$HOME/.config/flowwatch/hosted.env}"
URL="${1:-${DATABASE_URL:-}}"

STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/flowwatch"
mkdir -p "$UNIT_DIR" "$(dirname "$HOSTED_ENV")" "$STATE_DIR"

for unit in flowwatch-indexer.service flowwatch-refresh.service flowwatch-refresh.timer flowwatch-keepalive.service flowwatch-keepalive.timer; do
  ln -sf "$ROOT_DIR/deploy/systemd/$unit" "$UNIT_DIR/$unit"
  echo "[install] linked $unit"
done

if [[ -n "$URL" ]]; then
  umask 077
  TMP_ENV="$(mktemp "${HOSTED_ENV}.XXXXXX")"
  {
    echo "# FlowWatch hosted database credentials (read by scripts/daily_refresh.sh)"
    printf 'DATABASE_URL=%q\n' "$URL"
    # Keep other settings the user added, e.g. FLOWWATCH_READONLY_ROLE.
    if [[ -f "$HOSTED_ENV" ]]; then
      grep -vE '^(DATABASE_URL=|# FlowWatch hosted database credentials)' "$HOSTED_ENV" || true
    fi
  } >"$TMP_ENV"
  mv "$TMP_ENV" "$HOSTED_ENV"
  chmod 600 "$HOSTED_ENV"
  echo "[install] wrote $HOSTED_ENV (0600)"
else
  echo "[install] no DATABASE_URL given; hosted sync will be skipped"
fi

systemctl --user daemon-reload
systemctl --user enable --now flowwatch-indexer.service
systemctl --user enable --now flowwatch-refresh.timer
systemctl --user enable --now flowwatch-keepalive.timer

echo
systemctl --user --no-pager --lines=0 status flowwatch-indexer.service || true
systemctl --user list-timers flowwatch-refresh.timer flowwatch-keepalive.timer --no-pager
echo
echo "[install] done. Logs:"
echo "  journalctl --user -u flowwatch-indexer -u flowwatch-refresh"
echo "  $HOME/.local/state/flowwatch/refresh.log"
