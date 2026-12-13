"""Безопасная сводка результата запроса: только счётчики и признаки, без значений из таблиц."""

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from chartgen.db import QueryResult

# Таблицы фактов: соединять обе с товаром в одном SELECT с агрегатами — источник размножения строк.
FACT_TABLES = {"synthetic.erp_sale_lines", "synthetic.inventory_snapshots"}
# Название не уникально (бывают дубли номенклатуры): группировать надо по ключу.
NAME_COLUMNS = {"item_name": "item_key", "item_title": "item_key"}


@dataclass
class ResultSummary:
    ok: bool
    row_count: int = 0
    columns: list[str] = field(default_factory=list)
    null_share: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    hints: dict[str, list[str]] = field(default_factory=dict)
    error: str = ""

    def as_feedback(self) -> str:
        if not self.ok:
            return f"Запрос не выполнен: {self.error}"
        parts = [
            f"Запрос выполнен: строк {self.row_count}, столбцы: {', '.join(self.columns)}."
        ]
        nulls = [
            f"{col} {share:.0%}" for col, share in self.null_share.items() if share > 0
        ]
        if nulls:
            parts.append("Доля NULL: " + ", ".join(nulls) + ".")
        if self.warnings:
            parts.append("Предупреждения: " + " ".join(self.warnings))
        else:
            parts.append("Предупреждений нет.")
        if self.hints:
            listed = "; ".join(
                f"{column}: " + ", ".join(f"'{value}'" for value in values)
                for column, values in self.hints.items()
            )
            parts.append(f"Допустимые значения справочных полей — {listed}.")
        return " ".join(parts)


def summarize(sql: str, result: QueryResult) -> ResultSummary:
    if not result.ok:
        return ResultSummary(ok=False, error=f"{result.error_kind}: {result.error}")

    summary = ResultSummary(
        ok=True, row_count=len(result.rows), columns=list(result.columns)
    )
    summary.warnings += _result_warnings(result, summary)
    summary.warnings += _sql_warnings(sql)
    return summary


def _result_warnings(result: QueryResult, summary: ResultSummary) -> list[str]:
    warnings = []
    rows = result.rows
    if not rows:
        warnings.append(
            "Пустой результат: проверьте фильтры, даты и написание значений."
        )
        return warnings
    if result.truncated:
        warnings.append(
            f"Строк больше {len(rows)}, показана часть: возможно, не хватает агрегации."
        )

    for i, col in enumerate(result.columns):
        nulls = sum(1 for row in rows if row[i] is None)
        summary.null_share[col] = round(nulls / len(rows), 2)
        if nulls == len(rows):
            warnings.append(
                f"Столбец {col} целиком пустой: проверьте условие соединения."
            )

    try:
        duplicates = len(rows) - len(set(rows))
    except TypeError:
        duplicates = 0
    if duplicates:
        warnings.append(
            f"Полностью одинаковых строк: {duplicates}. Проверьте, не размножились ли строки "
            "при соединении; если это разные объекты, добавьте ключ (например, item_key)."
        )
    return warnings


def _sql_warnings(sql: str) -> list[str]:
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except ParseError:
        return []
    warnings = []

    for select in tree.find_all(exp.Select):
        direct_tables = {
            f"{t.db}.{t.name}".lower()
            for t in select.find_all(exp.Table)
            if t.find_ancestor(exp.Select) is select
        }
        has_aggregate = any(proj.find(exp.AggFunc) for proj in select.expressions)
        if has_aggregate and FACT_TABLES <= direct_tables:
            warnings.append(
                "Продажи и остатки соединены в одном SELECT с агрегатами: строки перемножаются "
                "и суммы завышаются. Посчитайте каждую таблицу отдельно (подзапрос или CTE) "
                "и соединяйте уже агрегированные результаты."
            )

    for group in tree.find_all(exp.Group):
        grouped = {c.name.lower() for c in group.find_all(exp.Column)}
        for name_col, key_col in NAME_COLUMNS.items():
            if name_col in grouped and key_col not in grouped:
                warnings.append(
                    f"Группировка по {name_col} без {key_col}: товары с одинаковым названием "
                    f"сольются в одну строку. Добавьте {key_col} в GROUP BY."
                )
    return warnings
