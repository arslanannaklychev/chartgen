"""Подсказка значений справочных полей, когда фильтр по ним дал пустой результат."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from chartgen.config import DbSettings
from chartgen.db import run_query

# Справочные поля, значения которых можно показывать модели. Чувствительных полей здесь нет.
HINT_COLUMNS = {
    "item_group": "synthetic.erp_products",
    "source_document_label": "synthetic.erp_sale_lines",
    "commission_detail": "synthetic.erp_sale_lines",
    "measure_unit": "synthetic.inventory_snapshots",
}
MAX_VALUES = 30
FILTER_NODES = (exp.EQ, exp.NEQ, exp.Like, exp.ILike, exp.In)


def filtered_hint_columns(sql: str) -> list[str]:
    try:
        tree = sqlglot.parse_one(sql, read="postgres")
    except ParseError:
        return []
    found = []
    for node in tree.find_all(*FILTER_NODES):
        for column in node.find_all(exp.Column):
            name = column.name.lower()
            if name in HINT_COLUMNS and name not in found:
                found.append(name)
    return found

def value_hints(sql: str, db_settings: DbSettings) -> dict[str, list[str]]:
    hints = {}
    for column in filtered_hint_columns(sql):
        table = HINT_COLUMNS[column]
        result = run_query(
            f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL "
            f"ORDER BY 1 LIMIT {MAX_VALUES}",
            db_settings,
        )
        if result.ok:
            hints[column] = [str(row[0]) for row in result.rows]
    return hints