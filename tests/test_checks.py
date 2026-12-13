from chartgen.checks import summarize
from chartgen.db import QueryResult

# Запросы из экспериментов с YandexGPT, Qwen и ChatGPT
YANDEX_SQL = """
SELECT p.item_name, COALESCE(SUM(sl.units_count), 0) AS sold, MAX(i.on_hand_units) AS stock
FROM synthetic.erp_products p
LEFT JOIN synthetic.erp_sale_lines sl ON p.item_key = sl.item_key
LEFT JOIN synthetic.inventory_snapshots i ON p.item_key = i.item_key
GROUP BY p.item_key, p.item_name
"""

QWEN_SQL = """
SELECT p.item_name, SUM(s.units_count) AS sold, inv.on_hand_units
FROM synthetic.erp_products p
LEFT JOIN synthetic.erp_sale_lines s ON p.item_key = s.item_key
LEFT JOIN (SELECT item_key, on_hand_units FROM synthetic.inventory_snapshots) inv
    ON p.item_key = inv.item_key
GROUP BY p.item_name, inv.on_hand_units
"""

GPT_SQL = """
WITH sales AS (
    SELECT item_key, SUM(units_count) AS sold FROM synthetic.erp_sale_lines GROUP BY item_key
), stock AS (
    SELECT DISTINCT ON (item_key) item_key, on_hand_units
    FROM synthetic.inventory_snapshots ORDER BY item_key, stock_day DESC
)
SELECT p.item_name, COALESCE(s.sold, 0), st.on_hand_units
FROM synthetic.erp_products p
LEFT JOIN sales s ON s.item_key = p.item_key
LEFT JOIN stock st ON st.item_key = p.item_key
"""

ROWS = [("Альфа", 5, 7), ("Бета", 0, 0), ("Гамма", 1, None), ("Бета", 2, 0)]


def ok(rows, columns=("item_name", "sold", "stock"), truncated=False):
    return QueryResult(ok=True, columns=list(columns), rows=rows, truncated=truncated)


def test_fan_out_is_detected():
    summary = summarize(YANDEX_SQL, ok(ROWS))
    assert any("перемножаются" in w for w in summary.warnings)


def test_group_by_name_is_detected():
    summary = summarize(QWEN_SQL, ok(ROWS))
    assert any("item_name без item_key" in w for w in summary.warnings)


def test_correct_query_has_no_warnings():
    summary = summarize(GPT_SQL, ok(ROWS))
    assert summary.warnings == []
    assert summary.null_share["stock"] == 0.25
    assert "Предупреждений нет" in summary.as_feedback()


def test_empty_result_warns():
    summary = summarize(GPT_SQL, ok([]))
    assert any("Пустой результат" in w for w in summary.warnings)


def test_duplicate_rows_warn():
    summary = summarize(GPT_SQL, ok([("Бета", 0, 0), ("Бета", 0, 0)]))
    assert any("одинаковых строк: 1" in w for w in summary.warnings)


def test_all_null_column_warns():
    summary = summarize(GPT_SQL, ok([("Альфа", 5, None), ("Бета", 0, None)]))
    assert any("stock целиком пустой" in w for w in summary.warnings)


def test_error_goes_to_feedback():
    failed = QueryResult(ok=False, error_kind="sql", error='column "x" does not exist')
    feedback = summarize("SELECT x FROM synthetic.erp_products", failed).as_feedback()
    assert feedback == 'Запрос не выполнен: sql: column "x" does not exist'

def test_hints_go_to_feedback():
    summary = summarize(GPT_SQL, ok([]))
    summary.hints = {"item_group": ["Группа А", "Группа Б"]}
    assert "item_group: 'Группа А', 'Группа Б'" in summary.as_feedback()