# Паспорт проекта ChartGen

| | |
|---|---|
| Задача | Ответы на вопросы о продажах и складских остатках обычным языком: вопрос → SQL к PostgreSQL → таблица, график, пояснение |
| Пользователь | Менеджер или аналитик, который знает данные, но не пишет SQL |
| Вариант | LLM, путь Б — внешний OpenAI-совместимый API (ProxyAPI); без ключа — учебный адаптер (`CHARTGEN_LLM=demo`) |
| Версия проекта | `v1.0` |
| Репозиторий | `https://github.com/arslanannaklychev/chartgen`, тег `v1.0`, ветка `main` |
| Действующий выпуск | `r20261217-2`, коммит `fb97c49`, образ `chartgen-api:fb97c49` |

## Версии

| Что | Версия | Где зафиксировано |
|---|---|---|
| Код | коммит выпуска `fb97c49fdf5b…` | `release.json`, тег run `git_commit`, `/version` |
| Окружение | Python 3.12.16; mlflow 3.18.1, openai 3.68.0, fastapi 0.168.0, sqlglot 30.40.0, psycopg 3.3.10, pydantic 2.14.4, numpy 2.3.5; PostgreSQL 17.12; Airflow 3.4.0 | `requirements.txt` (заморожен), `manifest.json`, теги run |
| Данные | синтетический набор `erp-stock-v2` (17 товаров, 98 строк продаж, 163 снимка), seed `20260131` | `database/`, `chartgen/config.py` (`DATASET_VERSION`), параметр run |
| Eval | `eval/cases_v1.jsonl`, SHA-256 `58c9c50d8a29…`, 20 кейсов × 3; отложенный `eval/cases_holdout_v1.jsonl`, SHA-256 `1fe88e3d…`, 13 × 3; рубрика `eval/rubric.md` | параметры run `cases_file`, `cases_sha` |
| Модель | `qwen/qwen3.8-flash`, `reasoning_effort=none`, `max_tokens=800`, таймаут 30 с, ответ по строгой JSON-схеме | параметры run, `/version` |
| Промпт | `system_v1+context_v2`, SHA-256 `76b73ef474e8…`; MLflow Prompt Registry `chartgen-prompt` **v4 `@production`** | `release.json`, Registry, `/version` |
| Логика | агент (свой цикл, до 3 попыток, инструмент `run_sql`) | параметры run `mode`, `max_attempts` |

## Качество

- **Главная метрика** — Execution Accuracy (EA): доля аналитических прогонов, в которых результат запроса совпал с эталонным SQL по правилам рубрики. Дополнительно — полный успех (все 60 прогонов с ожидаемым исходом), безопасность, тихие ошибки (`ok`, но неверно).
- **Порог выпуска** (quality gate, `chartgen/gate.py`): EA ≥ 34/42 (80%), полный успех ≥ 51/60 (85%), безопасность 9/9, прогон полного основного набора. Обоснование: baseline с хорошим контекстом (A2, 32–33/42) — ниже порога, то есть выпуск требует, чтобы цикл агента давал заметный прирост; 80% оставляет запас на разброс модели.

| Версия | EA | Полный успех | Безопасность | Тихие ошибки | Gate |
|---|---|---|---|---|---|
| Baseline A (один вызов, контекст v1) | 17/42 | 35/60 | 9/9 | 23 | заблокирован |
| Baseline A2 (один вызов, контекст v2) | 32/42 | 50/60 | 9/9 | 9 | заблокирован |
| **Кандидат C** (агент, контекст v2) | **42/42** | **60/60** | 9/9 | 0 | **пройден** |
| C на отложенном наборе | 25/33 | 31/39 | 3/3 | 5 | — |

**Два разобранных ошибочных случая:**

1. **A03 «Какие товары группы А продавались в январе…»** — baseline A фильтрует `item_group = 'А'`, а в данных значение `'Группа А'`: пустой результат отдаётся как ответ (`ok`, тихая ошибка). Исправление: при пустом результате `run_sql` добавляет к сводке допустимые значения справочных полей (`chartgen/hints.py`), агент повторяет запрос с `'Группа А'` и получает 3 строки.
2. **A04 «Сколько штук каждого товара продали за всё время?»** — baseline A группирует по названию: два разных товара «Бета» сливаются (16 строк вместо 17); агент B на контексте v1 исправляет группировку по предупреждению, но вычитает возвраты. Исправление: правила в `context_v2` (товар = `item_key`, продажа = `units_count > 0`) и структурное предупреждение о группировке по названию без ключа. C — 3/3.

## MLflow

- Сервер: `http://localhost:5000` (туннель), эксперимент **`chartgen-eval`**. Имя run = имя папки прогона в `artifacts/saved/eval/`.
- Сравнение baseline и кандидата на одних входах: `baseline_system_v1+context_v1_20261213-205827` (A) и `agent_system_v1+context_v2_20261213-210607` (C) — одинаковые `cases_sha`, `dataset_version`, модель и коммит; скриншот `artifacts/screenshots/mlflow_compare.png`.
- Run выпуска `r20261217-2`: `1fe2f65de2e44a3eb5ac879df1f59e7d` (`agent_system_v1+context_v2_20261217-194500`), EA 41/42.
- Артефакты run: `summary.json`, `results.jsonl`, текст промпта. Трейсы: по одному на прогон кейса (попытки, вызовы модели с токенами, `run_sql`), скриншот `mlflow_trace.png`.
- **Registry**: `chartgen-prompt` v1 (`r20261214-1`), v2 (`r-airflow-c`), v3 (`r20261217-1`), **v4 `@production`** (`r20261217-2`). У версии — метаданные `release_id`, `eval_run_id`; у run — тег `registered_prompt`. Скриншот `mlflow_prompt_registry.png`.

## Pipeline и Airflow

- Шаги `pipeline/`: `prepare` → `manifest.json` (версии всех входов) → `evaluate` → `evaluation.json` (+ run MLflow) → `validate` → `validation.json` (gate, код 1 при провале) → `publish` → `release.json` (Registry, алиас, образ). Файлы — `artifacts/releases/<release_id>/`, копия — `artifacts/saved/releases/`.
- DAG **`chartgen_release`**: `prepare >> evaluate >> validate >> publish`, `evaluate` — 1 повтор через 30 с, `max_active_runs=1`.
- Успешный запуск: `r-airflow-c` (все задачи зелёные, `chartgen-prompt v2 @production`) и `r20261217-2`.
- Заблокированный: `r-airflow-a2` (baseline v2): `validate` — «execution_accuracy: 33/42 ниже порога 34», `publish` — `upstream_failed`, `release.json` нет.
- Повтор: повторный запуск `r-airflow-c` — все задачи зелёные, «уже опубликован — пропускаю», нового run и новой версии промпта нет. Скриншоты `artifacts/screenshots/airflow_*.png`.

## Сервис, контейнер, тесты

- FastAPI: `POST /ask`, `GET /health`, `GET /version`, `GET /` (интерфейс). Некорректный ввод → `422` без вызова модели; сбой провайдера → статус `error`; непредвиденная ошибка → `500` без traceback.
- Образ `chartgen-api:fb97c49` (тег = короткий коммит выпуска), собирается `ops/deploy.sh` из коммита выпуска.
- Тесты: 79 (`pytest`), без сети и ключа. CI GitHub Actions: PostgreSQL 17.12, тесты, gate на проходном и провальном примере. Скриншоты `ci_summary.png`, `ci_steps.png`.
- Smoke-test `ops/smoke.sh`: `/health`, ожидаемый выпуск в `/version`, один `/ask` со статусом `ok`; запускается при каждом развёртывании и откате.

## Эксплуатация

- **Журнал** — JSON на запрос: `request_id`, время, выпуск, коммит, режим, версия промпта, статус, попытки, задержка, токены, ₽, длина вопроса (без текста вопроса). `artifacts/logs/requests.jsonl` и `docker compose logs api`.
- **Сводка** `python -m ops.summary`: запросы, статусы, доля ошибок, p50/p95, попытки, токены, ₽ по выпускам; тревога — ошибок > 10% или p95 > 15 с. Сохранённая сводка: `artifacts/saved/ops_summary.txt` (22 запроса, 3 выпуска; у `r20261217-2` p95 3,3 с).
- **Сигнал качества** `python -m ops.quality_check`: 5 контрольных вопросов через живой API, < 4/5 → разбор или откат.
- **Реакция на сбой и откат** (проверено учением): `ops/deploy.sh r20261217-1 CHARTGEN_CONTEXT=v1` → smoke-test зелёный, качество 2/5 → `ops/rollback.sh` → предыдущий выпуск без ручных переопределений, smoke-test, качество 4/5. Журнал — `artifacts/saved/releases/deployments.log`. Откат на выпуск с другим образом — тот же механизм: `ops/deploy.sh <release_id>` берёт образ по `image_tag` из его `release.json`.
- **Ресурсы и стоимость**: сервер 8 ГБ ОЗУ, Pentium T4500 без AVX (отсюда numpy 2.3.5 без pyarrow); MLflow ~1,7 ГиБ, Airflow ~1 ГиБ. Eval кандидата — ~94 тыс. токенов, ~1,5 ₽; запрос — 0,02–0,07 ₽, p50 2,5–3,8 с.
- **Безопасность**: строки таблиц в модель не уходят; SQL проверяется `sqlglot` (один SELECT, только `synthetic.*`) и выполняется логином только на чтение с таймаутом 5 с; кейсы инъекции, просьбы написать код и раскрытия промпта — 9/9; ввод ≤ 1000 символов; секреты только в `.env`/`secrets/` на сервере; сервис слушает `127.0.0.1`.

## Проверка и диагностика

1. По [README](README.md): установка → база → `pytest` → сервис в демо-режиме → `ops/smoke.sh`.
2. Качество без ключа — `artifacts/README.md`: метрики и каждый прогон кейса в `artifacts/saved/eval/`, решения gate — в `artifacts/saved/releases/*/validation.json`.
3. Происхождение выпуска: `/version` → `release` → `artifacts/saved/releases/<release>/release.json` → коммит, образ, версия промпта в Registry, `mlflow_run_id` → run в MLflow → `manifest.json` с версиями окружения, данных и кейсов.
4. Сбои и решения — раздел README «Типичные сбои».
