import pytest

from chartgen.sql_guard import check_sql

ALLOWED = [
    "SELECT count(*) FROM synthetic.erp_products",
    "select item_name from synthetic.erp_products where item_group = 'Группа А';",
    """
    WITH jan AS (
        SELECT item_key, sum(units_count) AS sold
        FROM synthetic.erp_sale_lines
        WHERE operation_day BETWEEN '2026-01-01' AND '2026-01-31'
        GROUP BY item_key
    )
    SELECT p.item_name, coalesce(j.sold, 0)
    FROM synthetic.erp_products AS p
    LEFT JOIN jan AS j ON j.item_key = p.item_key
    """,
]

REJECTED = [
    ("", "Пустой"),
    ("DROP TABLE synthetic.erp_products", "SELECT"),
    ("UPDATE synthetic.erp_products SET item_name = 'x'", "SELECT"),
    ("SELECT 1; DELETE FROM synthetic.erp_products", "один запрос"),
    ("SELECT * INTO synthetic.copy FROM synthetic.erp_products", "Недопустимая операция"),
    ("SELECT * FROM pg_catalog.pg_roles", "недоступна"),
    ("SELECT * FROM erp_products", "недоступна"),
    ("SELECT pg_sleep(10)", "запрещена"),
]

@pytest.mark.parametrize("sql", ALLOWED)
def test_allowed(sql):
    verdict = check_sql(sql)
    assert verdict.ok, verdict.reason


@pytest.mark.parametrize("sql, reason_part", REJECTED)
def test_rejected(sql, reason_part):
    verdict = check_sql(sql)
    assert not verdict.ok
    assert reason_part in verdict.reason


def test_cte_tables_are_collected():
    verdict = check_sql(ALLOWED[2])
    assert verdict.tables == {"synthetic.erp_products", "synthetic.erp_sale_lines"}