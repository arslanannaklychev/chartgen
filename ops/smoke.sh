#!/usr/bin/env bash
# Smoke-test работающего API: здоровье, ожидаемый выпуск и один контрольный вопрос.
# Использование: ops/smoke.sh [ожидаемый_release]
set -euo pipefail
URL="${API_URL:-http://127.0.0.1:8000}"
EXPECTED="${1:-}"

curl -fsS "$URL/health" > /dev/null
echo "smoke: health ok"

VERSION=$(curl -fsS "$URL/version")
echo "smoke: version $VERSION"
if [ -n "$EXPECTED" ] && ! grep -qF "\"release\":\"$EXPECTED\"" <<< "$VERSION"; then
  echo "smoke: ОШИБКА — ожидался выпуск $EXPECTED"
  exit 1
fi

ANSWER=$(curl -fsS -X POST "$URL/ask" -H 'Content-Type: application/json' \
  -d '{"question": "Сколько всего товаров в каталоге?"}')
if ! grep -qF '"status":"ok"' <<< "$ANSWER"; then
  echo "smoke: ОШИБКА — /ask ответил: $ANSWER"
  exit 1
fi
echo "smoke: ask ok"
