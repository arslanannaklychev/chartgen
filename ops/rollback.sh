#!/usr/bin/env bash
# Откат: развернуть предыдущий выпуск из журнала развёртываний (без ручных переопределений).
set -euo pipefail
cd "$(dirname "$0")/.."

LOG=artifacts/releases/deployments.log
CURRENT=$(tail -1 "$LOG" | awk '{print $2}')
PREVIOUS=$(awk '{print $2}' "$LOG" | grep -vF '+override' | grep -vxF "$CURRENT" | tail -1 || true)
if [ -z "$PREVIOUS" ]; then
  echo "rollback: в журнале нет предыдущего выпуска"
  exit 1
fi
echo "rollback: $CURRENT → $PREVIOUS"
exec ops/deploy.sh "$PREVIOUS"
