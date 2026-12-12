"""Выполнение проверенного SQL под логином приложения: только чтение, таймаут, лимит строк."""

import time
from dataclasses import dataclass, field

import psycopg

from chartgen.config import DbSettings

MAX_ROWS = 500
TIMEOUT_MS = 5000


@dataclass
class QueryResult:
    ok: bool
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    truncated: bool = False
    error_kind: str = ""
    error: str = ""
    latency_s: float = 0.0


def run_query(
    sql: str,
    settings: DbSettings,
    max_rows: int = MAX_ROWS,
    timeout_ms: int = TIMEOUT_MS,
) -> QueryResult:
    started = time.perf_counter()
    result = _run(sql, settings, max_rows, timeout_ms)
    result.latency_s = round(time.perf_counter() - started, 3)
    return result


def _run(sql: str, settings: DbSettings, max_rows: int, timeout_ms: int) -> QueryResult:
    try:
        conn = psycopg.connect(
            host=settings.host,
            port=settings.port,
            dbname=settings.name,
            user=settings.user,
            password=settings.password,
            connect_timeout=5,
        )
    except psycopg.OperationalError:
        return QueryResult(
            ok=False, error_kind="unavailable", error="База данных недоступна"
        )

    try:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(f"SET LOCAL statement_timeout = {int(timeout_ms)}")
            cur.execute(sql)
            if cur.description is None:
                return QueryResult(
                    ok=False, error_kind="sql", error="Запрос не вернул таблицу"
                )
            columns = [col.name for col in cur.description]
            rows = cur.fetchmany(max_rows + 1)
    except psycopg.errors.QueryCanceled:
        return QueryResult(
            ok=False,
            error_kind="timeout",
            error=f"Запрос выполнялся дольше {timeout_ms} мс и был прерван",
        )
    except psycopg.Error as exc:
        message = exc.diag.message_primary or str(exc).splitlines()[0]
        return QueryResult(ok=False, error_kind="sql", error=message)
    finally:
        conn.close()

    return QueryResult(
        ok=True, columns=columns, rows=rows[:max_rows], truncated=len(rows) > max_rows
    )
