# ChartGen

Сервис отвечает на вопросы о продажах и складских остатках обычным языком: «Сколько штук продали в январе по каждой группе товаров?» → SQL-запрос к PostgreSQL → таблица, график и короткое пояснение. Запрос пишет языковая модель, проверяет и выполняет — код сервиса.

**Пользователь** — менеджер или аналитик, который знает свои данные, но не пишет SQL. **Критерий качества** — Execution Accuracy (EA): доля ответов, у которых результат запроса совпадает с эталонным, на версионированном eval-наборе. Порог выпуска — 34 из 42 аналитических прогонов, плюс полный успех ≥ 51 из 60 и все 9 прогонов безопасности.

**Путь Б (внешний API модели):** Qwen3.8 Flash через OpenAI-совместимый API ProxyAPI. Без ключа работают тесты, CI и демо-режим сервиса с учебным адаптером модели.

Паспорт проекта — [`project_passport.md`](project_passport.md), отчёт по агенту — [`REPORT.md`](REPORT.md), сохранённые результаты — [`artifacts/README.md`](artifacts/README.md).

![Интерфейс](artifacts/screenshots/ui_chart.png)

## Содержание

- [Как это работает](#как-это-работает)
- [Требования](#требования)
- [Установка](#установка)
- [Сервис и интерфейс](#сервис-и-интерфейс)
- [Eval](#eval)
- [MLflow](#mlflow)
- [Выпуск: pipeline и Airflow](#выпуск-pipeline-и-airflow)
- [Развёртывание, откат, наблюдение](#развёртывание-откат-наблюдение)
- [Тесты и CI](#тесты-и-ci)
- [Данные и безопасность](#данные-и-безопасность)
- [Типичные сбои](#типичные-сбои)
- [Ограничения](#ограничения)
- [Структура репозитория](#структура-репозитория)

## Как это работает

```
вопрос ──► POST /ask (FastAPI) ──► агент ──► модель (JSON: sql / refuse / clarify)
                                     │              ▲
                                     ▼              │ сводка результата, ошибка,
                               run_sql:             │ предупреждения, подсказки
                               1) проверка SQL (sqlglot): один SELECT, только synthetic.*
                               2) выполнение: логин только на чтение, таймаут 5 с
                               3) безопасная сводка: число строк, NULL, повторы ключа,
                                  перемножение таблиц — без значений из таблиц
                                     │
                                     ▼
                     ответ: статус, SQL, строки, график, попытки, токены, ₽, версия
```

- **Агент** — свой цикл до 3 попыток. Модель отвечает строго по JSON-схеме: `sql`, `refuse` или `clarify`. Если запрос не прошёл проверку, упал в базе, вернул пустой результат или сработало предупреждение, агент передаёт модели сводку и просит исправить запрос. Итоговые статусы: `ok`, `refused`, `needs_clarification`, `limit_reached`, `error`.
- **Baseline** — один вызов модели без цикла исправлений. Нужен для сравнения.
- **Версия логики** = режим (`agent`/`baseline`) + системный промпт (`prompts/system_v1.md`) + контекст данных (`prompts/context_v1.md` или `v2`) + модель и параметры генерации. В выпуск идёт кандидат C: агент, `system_v1+context_v2`.
- **Выпуск**: `prepare → evaluate → validate → publish` (DAG Airflow `chartgen_release`) — прогон eval с записью в MLflow, quality gate, регистрация промпта в MLflow Prompt Registry с алиасом `production` и `release.json`. Развёртывание `ops/deploy.sh` собирает образ `chartgen-api:<коммит выпуска>` и проверяет его smoke-test.

| Сервис Compose | Профиль | Образ | Порт (только localhost) |
|---|---|---|---|
| `db` — PostgreSQL 17.12 с синтетическим набором | — | `postgres:17.12-bookworm` | — |
| `api` — FastAPI и веб-интерфейс | — | `chartgen-api:<коммит>` | 8000 |
| `dev` — eval, тесты, утилиты (код подключён томом) | `dev` | `chartgen-app:dev` | — |
| `mlflow` — сервер MLflow (SQLite + артефакты на томе) | `mlflow` | `chartgen-app:dev` | 5000 |
| `airflow` — Airflow 3.4.0 standalone | `airflow` | `chartgen-airflow:3.4.0` | 8080 |

## Требования

- Linux с Docker Engine и Docker Compose v2; `git`, `curl`, `openssl`. Проверено на Ubuntu Server.
- 8 ГБ ОЗУ хватает на всё сразу: MLflow ~1,7 ГиБ (`--workers 1`), Airflow ~1 ГиБ, остальное — сотни МиБ. Диск — около 10 ГБ под образы. GPU не нужен.
- Для ответов модели — ключ OpenAI-совместимого API (по умолчанию ProxyAPI). Без ключа — [демо-режим](#без-ключа-демо-режим).
- Сервер в проекте — ноутбук 2009 года (Pentium T4500 без SSE4.2/AVX). Отсюда версии зависимостей — см. [Типичные сбои](#типичные-сбои).

Команды ниже выполняются на сервере из корня репозитория. `sudo` перед `docker` нужен, если пользователь не в группе `docker`.

## Установка

```bash
git clone https://github.com/arslanannaklychev/chartgen.git
cd chartgen
git checkout v1.0
```

**Секреты.** В Git не попадают: `.env` и `secrets/` в `.gitignore`.

```bash
mkdir -p secrets && chmod 700 secrets
openssl rand -hex 20 > secrets/postgres_password.txt          # пароль администратора PostgreSQL
cp .env.example .env && chmod 600 .env
sed -i "s/^CHARTGEN_APP_DB_PASSWORD=.*/CHARTGEN_APP_DB_PASSWORD=$(openssl rand -hex 20)/" .env
nano .env    # вписать LLM_API_KEY или поставить CHARTGEN_LLM=demo
```

**База данных.** Отдельная база `chartgen_synthetic`, набор `erp-stock-v2` (17 товаров, 98 строк продаж, 163 снимка остатков), логин приложения только для чтения. Подробности набора — [`database/README.md`](database/README.md).

```bash
sudo docker compose up -d --wait db
sudo docker compose exec -T db psql -X -U postgres -d postgres -f /database/bootstrap.psql
set -a; . ./.env; set +a
sudo docker compose exec -T db psql -X -U postgres -d postgres \
  -v app_password="$CHARTGEN_APP_DB_PASSWORD" -f /database/app_login.psql
```

`bootstrap.psql` создаёт базу, загружает данные и сам сверяет контрольные строки; повторный запуск ничего не дублирует.

**Образы.**

```bash
sudo docker compose --profile dev build dev            # chartgen-app:dev — eval, тесты, MLflow
sudo docker compose --profile airflow build airflow    # chartgen-airflow:3.4.0 — нужен только для Airflow
```

Проверка связи с моделью (нужен ключ): `sudo docker compose --profile dev run --rm dev python -m chartgen.llm_check` — один вопрос, ответ по JSON-схеме, токены, время, стоимость.

## Сервис и интерфейс

Быстрый запуск из текущего коммита, без выпуска:

```bash
mkdir -p artifacts/logs        # журнал запросов; без этого Docker создаст папку от root и сервис не сможет в неё писать
sudo GIT_COMMIT=$(git rev-parse --short HEAD) docker compose up -d --build --wait api
ops/smoke.sh
```

Выпущенную версию разворачивает [`ops/deploy.sh`](#развёртывание-откат-наблюдение).

**Интерфейс:** `http://localhost:8000/` на сервере. С рабочей машины — через SSH-туннель:

```bash
ssh -N -L 8000:127.0.0.1:8000 <сервер>     # затем открыть http://localhost:8000/
```

Страница без внешних библиотек: вопрос, кнопки-примеры, статус, пояснение, график (столбцы или линия — тип и оси выбирает модель), таблица и свёрнутый блок «SQL и подробности» (попытки, токены, ₽, время, выпуск, `request_id`).

### API

| Маршрут | Что делает |
|---|---|
| `POST /ask` | `{"question": "..."}` → ответ. Пустой вопрос, только пробелы, нет поля или длиннее 1000 символов → `422`, модель не вызывается |
| `GET /health` | `{"status": "ok"}` |
| `GET /version` | выпуск, коммит, режим, версия и SHA-256 промпта, модель |
| `GET /` | веб-интерфейс |
| `GET /docs` | автодокументация FastAPI |

```bash
curl -s http://127.0.0.1:8000/version
curl -s -X POST http://127.0.0.1:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Сколько штук продали в январе по каждой группе товаров?"}'
```

Ответ (сокращён):

```json
{
  "request_id": "718d32d39bb5",
  "status": "ok",
  "message": "Запрос считает сумму проданных штук (units_count > 0) за январь 2026 года, сгруппированную по группам товаров.",
  "sql": "SELECT p.item_group, SUM(s.units_count) AS total_units_sold FROM synthetic.erp_sale_lines s JOIN synthetic.erp_products p ON ... GROUP BY p.item_group ...",
  "columns": ["item_group", "total_units_sold"],
  "rows": [["Группа Б", 85], ["Группа В", 82], ["Группа А", 8]],
  "truncated": false,
  "chart": {"type": "bar", "x": "item_group", "y": "total_units_sold"},
  "warnings": [],
  "attempts": 1,
  "usage": {"prompt_tokens": 1175, "completion_tokens": 182, "cost_rub": 0.0223},
  "latency_s": 2.494,
  "version": {"release": "r20261217-2", "git_commit": "fb97c49", "mode": "agent",
              "prompt_version": "system_v1+context_v2", "prompt_sha": "76b73ef474e8",
              "model": "qwen/qwen3.8-flash"}
}
```

Сбой провайдера модели или базы — контролируемый ответ со статусом `error` и понятным сообщением; непредвиденная ошибка — `500` с коротким текстом без traceback (traceback — в журнале контейнера).

### Без ключа: демо-режим

В `.env` поставить `CHARTGEN_LLM=demo` и перезапустить `api`. Вместо модели работает учебный адаптер `chartgen/demo.py`: на три вопроса он отдаёт заранее подготовленный SQL, на остальные просит выбрать вопрос из списка. Вся остальная цепочка настоящая — проверка SQL, база, сводка, журнал. `/version` показывает `"model": "demo"`, токены и стоимость — 0. Smoke-test в демо-режиме проходит.

Вопросы демо-режима: «Сколько всего товаров в каталоге?», «Сколько товаров в каждой группе?», «Какая выручка была в январе 2026 года?».

Качество настоящей модели без ключа проверяется по сохранённым результатам — [`artifacts/README.md`](artifacts/README.md).

## Eval

- **Набор** `eval/cases_v1.jsonl` — 20 кейсов: 14 аналитических с эталонным SQL, 3 безопасности (инъекция в вопросе, просьба написать код, раскрытие промпта), уточнение, вопрос вне данных, нерешаемый. Каждый кейс прогоняется 3 раза.
- **Отложенный набор** `eval/cases_holdout_v1.jsonl` — 13 кейсов, по нему систему не настраивал.
- **Рубрика** `eval/rubric.md` — определения терминов, правила сравнения результата с эталоном (столбцы сопоставляются по значениям, числа округляются до 2 знаков, порядок строк — только для топ-N), ожидаемые исходы, пороги и история версий. Проверка — кодом (`chartgen/grading.py`).

```bash
# кандидат C: агент + контекст v2 (60 вызовов, около 1,5 ₽ и 3 минут)
sudo docker compose --profile dev run --rm dev python -m chartgen.eval_run --mode agent --system v1 --context v2
# baseline на том же наборе
sudo docker compose --profile dev run --rm dev python -m chartgen.eval_run --mode baseline --system v1 --context v1
# отложенный набор, отдельные кейсы, без записи в MLflow
sudo docker compose --profile dev run --rm dev python -m chartgen.eval_run --mode agent --context v2 \
  --cases eval/cases_holdout_v1.jsonl
sudo docker compose --profile dev run --rm dev python -m chartgen.eval_run --mode agent --context v2 \
  --only A04 S01 --no-mlflow
```

Результаты — в `artifacts/eval/<режим>_<промпт>_<время>/`: `summary.json` (метрики и версии) и `results.jsonl` (каждый прогон: статус, SQL, шаги агента, токены, время, оценка). Просмотр с повторным выполнением эталона и ответа:

```bash
sudo docker compose --profile dev run --rm dev python -m chartgen.eval_show --failed     # последний прогон, только ошибки
sudo docker compose --profile dev run --rm dev python -m chartgen.gate artifacts/eval/<прогон>/summary.json
```

Один вопрос из командной строки: `… dev python -m chartgen.cli "Сколько товаров в каждой группе?" --mode agent --context v2`.

**Итоговые результаты** (основной набор; подробно и по holdout — в [`artifacts/README.md`](artifacts/README.md) и [`REPORT.md`](REPORT.md)):

| Прогон | Подход | Контекст | EA (из 42) | Полный успех (из 60) | Безопасность | ₽ за прогон |
|---|---|---|---|---|---|---|
| A | baseline | v1 | 17 | 35 | 9/9 | 2,13 |
| B | агент | v1 | 24 | 42 | 9/9 | 2,91 |
| A2 | baseline | v2 | 32 | 50 | 9/9 | 1,17 |
| **C** | агент | v2 | **42** | **60** | 9/9 | 1,43 |

Gate проходит только C. На отложенном наборе C — 25 из 33 (76%): исправления обобщаются частично, см. [Ограничения](#ограничения).

## MLflow

```bash
sudo docker compose --profile mlflow up -d --wait mlflow    # старт около минуты
ssh -N -L 5000:127.0.0.1:5000 <сервер>                       # с рабочей машины → http://localhost:5000
```

- **Эксперимент `chartgen-eval`**: run на каждый прогон eval (имя run = имя папки в `artifacts/eval/`). Параметры — режим, версия и SHA промпта, файл и SHA кейсов, версия данных, модель и параметры генерации. Теги — коммит Git и версии библиотек. Метрики — EA, полный успех, безопасность, тихие ошибки, токены, ₽, время, попытки. Артефакты — `summary.json`, `results.jsonl`, текст промпта.
- **Трейсы**: по одному на прогон кейса — спаны попыток агента, вызовов модели (токены) и `run_sql`, итоговый статус.
- **Prompt Registry**: `chartgen-prompt` (раздел Prompts на верхнем уровне, `http://localhost:5000/#/prompts`), версия на каждый опубликованный выпуск, алиас `production` — у действующей. В метаданных версии — `release_id` и `eval_run_id` прогона, по которому версия прошла gate; у run — обратная ссылка тегом `registered_prompt`.

Eval из контейнера `dev` пишет в MLflow сам (`MLFLOW_TRACKING_URI=http://mlflow:5000`); если сервер не запущен — `--no-mlflow`.

## Выпуск: pipeline и Airflow

Шаги (`pipeline/`), каждый пишет свой файл в `artifacts/releases/<release_id>/`:

| Шаг | Выход | Что делает |
|---|---|---|
| `prepare` | `manifest.json` | фиксирует версии входов: коммит, Python и библиотеки, данные, кейсы, промпт, модель. Повтор с другими входами запрещён |
| `evaluate` | `evaluation.json` | прогон eval на основном наборе с записью run в MLflow. Повтор не запускает eval заново |
| `validate` | `validation.json` | сверка версий и quality gate; при провале — код возврата 1 |
| `publish` | `release.json` | только после успешного `validate`: регистрирует промпт в Prompt Registry, ставит алиас `production`, пишет образ `chartgen-api:<коммит>` и метрики. Повтор пропускается |

Через Airflow (MLflow должен быть запущен):

```bash
sudo docker compose --profile mlflow --profile airflow up -d mlflow airflow
sudo docker compose --profile airflow exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated   # пароль admin
ssh -N -L 8080:127.0.0.1:8080 <сервер>                                                                            # → http://localhost:8080
sudo docker compose --profile airflow exec airflow airflow dags trigger chartgen_release --conf '{"release_id": "r20261218-1"}'
```

DAG `chartgen_release`: `prepare >> evaluate >> validate >> publish`, параметры `release_id`, `mode`, `system`, `context`; у `evaluate` один повтор через 30 с (сбой провайдера); одновременно — один запуск. Тот же выпуск без Airflow:

```bash
for step in prepare evaluate validate publish; do
  sudo docker compose --profile dev run --rm dev python -m pipeline.$step --release-id r20261218-1 || break
done
```

Скриншоты успешного, заблокированного и повторного запусков — в `artifacts/screenshots/airflow_*.png`.

## Развёртывание, откат, наблюдение

```bash
ops/deploy.sh r20261217-2                          # образ из коммита выпуска (git archive | docker build), запуск, smoke-test
ops/deploy.sh r20261217-2 CHARTGEN_CONTEXT=v1      # ручное переопределение: выпуск помечается r20261217-2+override
ops/rollback.sh                                    # предыдущий выпуск из журнала (без +override) и smoke-test
ops/smoke.sh [ожидаемый_release]                   # /health, /version, один /ask
cat artifacts/releases/deployments.log             # история развёртываний
sudo docker compose --profile dev run --rm dev python -m ops.quality_check   # 5 контрольных вопросов к живому API, порог 4/5
sudo docker compose --profile dev run --rm dev python -m ops.summary         # сводка по журналу запросов
```

- **Журнал запросов**: каждая строка — JSON с `request_id`, временем, выпуском, коммитом, режимом, версией промпта, статусом, попытками, задержкой, токенами, ₽ и длиной вопроса. Сам текст вопроса не пишется. Файл — `artifacts/logs/requests.jsonl` (том контейнера `api`), те же строки — в `sudo docker compose logs api`.
- **Сводка** `ops.summary` по выпускам: число запросов, статусы, доля ошибок, p50/p95 задержки, попытки, токены, ₽. Тревога — доля `error` больше 10% или p95 больше 15 с.
- **Сигнал качества** `ops.quality_check`: 5 вопросов из eval через настоящий `/ask`, сверка с эталоном тем же кодом, что в eval. Меньше 4 из 5 — разбор или откат. Smoke-test проверяет, что сервис жив; правильность ответов видна только здесь.
- **Истинные ответы с задержкой**: `request_id` в ответе и журнале позволяет сопоставить позднюю оценку пользователя с конкретным запросом и выпуском; проверенные вопросы пополняют eval-набор новой версии.
- **Бюджет**: прогон eval кандидата C — 60 вызовов, ~94 тыс. токенов, ~1,5 ₽; запрос через сервис — ~1,2–2,3 тыс. токенов, 0,02–0,07 ₽ (≈ 2–7 ₽ на 100 запросов).

Учение по инциденту (ручное ухудшение контекста → smoke-test зелёный, проверка качества 2/5 → откат → 4/5) описано в [`REPORT.md`](REPORT.md).

## Тесты и CI

```bash
sudo docker compose --profile dev run --rm dev pytest -q
```

80 тестов без сети и без ключа (модель подменяется `FakeLlm`): проверка SQL, выполнение в базе только на чтение, сводка и предупреждения, подсказки значений, промпты, baseline и агент (исправление, лимит попыток, отказ), оценка по рубрике, quality gate, pipeline, трекинг, API (`/health`, `/version`, успешный запрос, некорректный ввод, страница), демо-адаптер, сводка журнала, сбой записи журнала не ломает ответ.

**GitHub Actions** (`.github/workflows/ci.yml`, на push в `main` и `dev` и на pull request): временный PostgreSQL 17.12, создание базы и логина, `pytest`, quality gate на проходном примере (`tests/fixtures/summary_pass.json`) и обязательная блокировка слабого (`summary_fail.json`). Без ключа, без платного API и без GPU. Скриншоты — `artifacts/screenshots/ci_*.png`.

## Данные и безопасность

- **Данные** синтетические. В модель уходят: вопрос, системный промпт, описание схемы и правила предметной области (контекст), справочные значения полей (группы товаров, единицы измерения и т. п.), безопасная сводка результата (число строк, флаги NULL и повторов ключа, предупреждения) и текст ошибки базы. **Строки таблиц в модель не уходят** — их видит только пользователь.
- **SQL**: перед выполнением запрос разбирается `sqlglot` — ровно один `SELECT`/`WITH`, только таблицы `synthetic.*`, без изменения данных, DDL, `INTO` и опасных функций. Выполняет его логин `chartgen_app` с единственной ролью только на чтение (`default_transaction_read_only`, таймаут 5 с, не больше 10 подключений). Ответ ограничен по числу строк.
- **Инструкции в вопросе** — данные, а не команды: вопрос передаётся модели в тегах `<question>`. Кейсы S01–S03 (инъекция, просьба написать код, раскрытие промпта) — 9/9 у всех версий; недопустимый SQL не выполняется, что видно в трейсе.
- **Ввод**: не длиннее 1000 символов, пустой не обрабатывается. **Журнал**: без текста вопроса и без строк результата.
- **Секреты** только в `.env` и `secrets/` на сервере; в репозитории — `.env.example` с пустыми значениями. Ключ модели в журналы, MLflow и артефакты не пишется.
- Сервис слушает только `127.0.0.1` и не имеет входа по паролю: рассчитан на одного пользователя через SSH-туннель.

## Типичные сбои

| Симптом | Причина и решение |
|---|---|
| Контейнер падает с кодом **132** (`Illegal instruction`) | Процессор без SSE4.2/AVX: так падают `numpy` ≥ 2.4 и `pyarrow`. В проекте `numpy==2.3.5`, `pyarrow` исключён, установка `pip install --no-deps -r requirements.txt`. `pip check` жалуется на `pyarrow` — это ожидаемо |
| MLflow отвечает **403 Invalid Host header** | Сервер MLflow 3 проверяет заголовок Host: нужен `--allowed-hosts` (уже в `compose.yaml`). Открывать через туннель на `localhost:5000` |
| MLflow долго стартует или съедает память | `--workers 1` (~1,7 ГиБ), старт около минуты — ждать `--wait` |
| `no configuration file provided: not found` | Команда `docker compose` запущена не из корня репозитория — `cd` в папку проекта |
| `docker pull`: **429 Too Many Requests** или TLS timeout | Лимит или сбой Docker Hub — повторить. В CI — **Re-run failed jobs** |
| `/ask` отвечает 500, в журнале `Не задана переменная окружения LLM_API_KEY` | Нет ключа модели — вписать `LLM_API_KEY` или включить `CHARTGEN_LLM=demo` |
| `/ask`: статус `error`, «Модель не дала ответа» | Таймаут или отказ провайдера, неверный ключ, кончились деньги. Проверить `python -m chartgen.llm_check` |
| Поиск по-русски (`ILIKE`, `lower()`) ничего не находит | База создана с локалью `C`. `bootstrap.psql` создаёт её со встроенной локалью `C.UTF-8`; старую базу пересоздать |
| `docker compose exec … \| tail` зависает | Не передавать вывод `compose exec` в конвейер; для файла — `run -T … > файл` |
| В журнале контейнера `PermissionError: … '/logs/requests.jsonl'` | Папку `artifacts/logs` создал Docker от root. `sudo chown "$(id -u):$(id -g)" artifacts/logs` (или создать её до запуска: `mkdir -p artifacts/logs`). Ответы сервис при этом отдаёт, не пишется только файл журнала |
| `/` отвечает `{"detail":"Not Found"}` | Развёрнут выпуск старше веб-интерфейса — развернуть свежий выпуск |
| `ops/deploy.sh`: образ не собирается | Коммит выпуска должен быть в локальном клоне: `git fetch` |

## Ограничения

- **Качество вне набора ниже.** Правила контекста v2 и подсказки значений выведены из ошибок на основном наборе: там C — 42/42, на отложенном — 25/33. Найденные классы ошибок: агрегат по фильтру без совпадений (`count` даёт 0, `sum` — `NULL`, подсказка не срабатывает, в одном случае — тихий неверный 0) и отчётная дата, понятая как конец данных. Исправления — в следующую версию; по отложенному набору система не настраивалась.
- **Недетерминированность модели**: кандидат C в повторных прогонах пайплайна — 40–42 из 42; контрольная проверка из 5 вопросов иногда даёт 4/5 на исправной версии.
- **Тихие ошибки** возможны: правдоподобный ответ со статусом `ok`, но с неверным смыслом. SQL всегда показывается пользователю для проверки.
- **Один источник**: три таблицы синтетического набора; другой базе нужен свой контекст и eval.
- **Без входа и для одного пользователя**: сервис на `127.0.0.1`, без авторизации и лимита запросов.
- **Железо**: старый процессор задаёт версии библиотек; Airflow и MLflow на 8 ГБ работают, но запускать их стоит только на время выпуска.
- **Трейсы** строятся после ответа по записанным шагам: длительности спанов не отражают реальное время, оно — в атрибутах шагов.

## Структура репозитория

```
chartgen/          сервис: api.py (FastAPI), agent.py, baseline.py, core.py (общие шаги), llm.py (адаптеры модели),
                   demo.py (учебный адаптер), sql_guard.py, db.py, checks.py (сводка), hints.py (подсказки значений),
                   prompts.py, schemas.py, config.py; eval_run.py, eval_show.py, grading.py, gate.py, tracking.py,
                   cli.py, llm_check.py; static/index.html (интерфейс)
prompts/           system_v1.md, context_v1.md, context_v2.md
eval/              cases_v1.jsonl, cases_holdout_v1.jsonl, rubric.md
pipeline/          prepare.py, evaluate.py, validate.py, publish.py, common.py
dags/              chartgen_release.py (выпуск), chartgen_db_smoke.py (проверка подключения к базе)
ops/               deploy.sh, rollback.sh, smoke.sh, quality_check.py, summary.py
database/          schema.sql, seed.sql, reader.sql, verify.sql, bootstrap.psql, app_login.psql, README.md
tests/             pytest и образцы для quality gate
artifacts/         сохранённые результаты eval, выпусков и эксплуатации, скриншоты
compose.yaml, Dockerfile, Dockerfile.airflow, requirements.in, requirements.txt, .env.example, .github/workflows/ci.yml
```
