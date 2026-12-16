#!/usr/bin/env bash
# Развернуть опубликованный выпуск: образ из коммита выпуска + конфигурация из release.json,
# затем smoke-test и запись в журнал развёртываний.
# Использование: ops/deploy.sh <release_id> [ПЕРЕМЕННАЯ=значение ...]
set -euo pipefail
cd "$(dirname "$0")/.."

RELEASE_ID="$1"
shift
REL="artifacts/releases/$RELEASE_ID/release.json"
if [ ! -f "$REL" ]; then
  echo "deploy: нет $REL — выпуск не опубликован"
  exit 1
fi
field() { python3 -c "import json; print(json.load(open('$REL'))['$1'])"; }

export GIT_COMMIT="$(field image_tag)"
export CHARTGEN_MODE="$(field mode)"
export CHARTGEN_SYSTEM="$(field system)"
export CHARTGEN_CONTEXT="$(field context)"
export CHARTGEN_RELEASE="$RELEASE_ID"
for override in "$@"; do
  export "$override"
  CHARTGEN_RELEASE="$RELEASE_ID+override"
done

if ! sudo docker image inspect "chartgen-api:$GIT_COMMIT" > /dev/null 2>&1; then
  echo "deploy: собираю chartgen-api:$GIT_COMMIT из коммита $(field git_commit)"
  git archive --format=tar "$(field git_commit)" \
    | sudo docker build -t "chartgen-api:$GIT_COMMIT" --build-arg GIT_COMMIT="$GIT_COMMIT" -
fi

mkdir -p artifacts/logs
sudo --preserve-env=GIT_COMMIT,CHARTGEN_MODE,CHARTGEN_SYSTEM,CHARTGEN_CONTEXT,CHARTGEN_RELEASE \
  docker compose up -d --no-build --wait api
ops/smoke.sh "$CHARTGEN_RELEASE"

echo "$(date -u +%FT%TZ) $CHARTGEN_RELEASE chartgen-api:$GIT_COMMIT $CHARTGEN_MODE $CHARTGEN_SYSTEM+$CHARTGEN_CONTEXT" \
  >> artifacts/releases/deployments.log
echo "deploy: развёрнут $CHARTGEN_RELEASE (chartgen-api:$GIT_COMMIT)"