import os

import pytest

from chartgen.config import load_db_settings
from chartgen.hints import filtered_hint_columns, value_hints

needs_db = pytest.mark.skipif(not os.environ.get("CHARTGEN_APP_DB_PASSWORD"), reason="нужна база")


def test_filtered_reference_columns_are_found():
    sql = ("SELECT p.item_name FROM synthetic.erp_products p "
           "JOIN synthetic.erp_sale_lines s ON s.item_key = p.item_key "
           "WHERE p.item_group = 'А' AND s.source_document_label ILIKE '%возв%'")
    assert set(filtered_hint_columns(sql)) == {"item_group", "source_document_label"}


def test_columns_outside_filters_are_ignored():
    sql = "SELECT item_group, count(*) FROM synthetic.erp_products GROUP BY item_group"
    assert filtered_hint_columns(sql) == []


@needs_db
def test_value_hints_list_groups():
    hints = value_hints("SELECT * FROM synthetic.erp_products WHERE item_group = 'А'",
                        load_db_settings())
    assert hints == {"item_group": ["Группа А", "Группа Б", "Группа В", "Оборудование"]}