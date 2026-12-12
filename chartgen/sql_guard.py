"""Проверка SQL от модели до выполнения: только один SELECT к разрешённым таблицам."""
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_SCHEMA = "synthetic"
ALLOWED_TABLES = {"erp_products", "erp_sale_lines", "inventory_snapshots"}

# Функции, не нужные для аналитики: ожидание, чтение файлов сервера, управление сессиями.
FORBIDDEN_FUNCTIONS = {
    "pg_sleep", "pg_read_file", "pg_read_binary_file", "pg_ls_dir", "pg_stat_file",
    "lo_import", "lo_export", "dblink", "pg_terminate_backend", "pg_cancel_backend",
    "set_config", "current_setting",
}

# Узлы, которых не должно быть нигде внутри запроса.
# Имена классов менялись между версиями sqlglot, поэтому берём только существующие.
_FORBIDDEN_NODE_NAMES = [
    "Insert", "Update", "Delete", "Merge", "Drop", "Create", "Alter",
    "TruncateTable", "Command", "Into", "Copy",
]
FORBIDDEN_NODES = tuple(getattr(exp, name) for name in _FORBIDDEN_NODE_NAMES if hasattr(exp, name))

@dataclass
class GuardVerdict:
    ok: bool
    reason: str = ""
    tables: set[str] = field(default_factory=set)
    
def check_sql(sql: str) -> GuardVerdict:
    if not sql or not sql.strip():
        return GuardVerdict(False, "Пустой запрос")

    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except ParseError as exc:
        first_line = str(exc).splitlines()[0]
        return GuardVerdict(False, f"Не удалось разобрать SQL: {first_line}")

    if len(statements) != 1:
        return GuardVerdict(False, "Разрешён ровно один запрос")
    tree = statements[0]

    if not isinstance(tree, exp.Query):
        return GuardVerdict(False, "Разрешены только запросы на чтение (SELECT)")
    
    forbidden = next(tree.find_all(*FORBIDDEN_NODES), None)
    if forbidden is not None:
        return GuardVerdict(False, f"Недопустимая операция: {forbidden.key.upper()}")

    for func in tree.find_all(exp.Func):
        name = func.name if isinstance(func, exp.Anonymous) else func.sql_name()
        if name.lower() in FORBIDDEN_FUNCTIONS:
            return GuardVerdict(False, f"Функция {name} запрещена")
        
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    allowed_list = ", ".join(f"{ALLOWED_SCHEMA}.{t}" for t in sorted(ALLOWED_TABLES))
    used = set()
    for table in tree.find_all(exp.Table):
        name, schema = table.name.lower(), table.db.lower()
        if not schema and name in cte_names:
            continue
        if schema != ALLOWED_SCHEMA or name not in ALLOWED_TABLES:
            full_name = f"{schema}.{name}" if schema else name
            return GuardVerdict(False, f"Таблица {full_name} недоступна. Разрешены: {allowed_list}")
        used.add(f"{schema}.{name}")

    return GuardVerdict(True, tables=used)