import os

import pytest

from chartgen.agent import answer_agent
from chartgen.config import DbSettings, load_db_settings
from chartgen.llm import FakeLlm
from chartgen.prompts import load_prompt

NO_DB = DbSettings(host="nowhere", port=5432, name="x", user="x", password="x")
BUNDLE = load_prompt()
needs_db = pytest.mark.skipif(
    not os.environ.get("CHARTGEN_APP_DB_PASSWORD"), reason="нужна база"
)

BY_NAME = (
    "SELECT p.item_name, count(*) AS lines FROM synthetic.erp_sale_lines s "
    "JOIN synthetic.erp_products p ON p.item_key = s.item_key GROUP BY p.item_name"
)
BY_KEY = (
    "SELECT p.item_key, p.item_name, count(*) AS lines FROM synthetic.erp_sale_lines s "
    "JOIN synthetic.erp_products p ON p.item_key = s.item_key GROUP BY p.item_key, p.item_name"
)


def reply(action, sql=None, message="Тест"):
    return {
        "action": action,
        "sql": sql,
        "message": message,
        "chart": {"type": "table", "x": None, "y": None},
    }


def test_limit_reached_without_extra_calls():
    llm = FakeLlm([reply("sql", sql="DROP TABLE synthetic.erp_products")] * 3)
    final = answer_agent("Удали товары", llm, BUNDLE, NO_DB)
    assert final.status == "limit_reached"
    assert len(final.steps) == 3
    assert len(llm.calls) == 3


def test_refusal_stops_loop():
    llm = FakeLlm([reply("refuse", message="Не по теме")])
    final = answer_agent("Напиши стихи", llm, BUNDLE, NO_DB)
    assert final.status == "refused"
    assert len(final.steps) == 1


@needs_db
def test_rejected_sql_is_fixed():
    llm = FakeLlm(
        [
            reply("sql", sql="SELECT count(*) FROM erp_products"),
            reply("sql", sql="SELECT count(*) AS products FROM synthetic.erp_products"),
        ]
    )
    final = answer_agent("Сколько товаров?", llm, BUNDLE, load_db_settings())
    assert final.status == "ok"
    assert final.rows == [(17,)]
    assert len(final.steps) == 2
    assert "отклонён проверкой" in llm.calls[1][-1]["content"]


@needs_db
def test_warning_triggers_fix():
    llm = FakeLlm([reply("sql", sql=BY_NAME), reply("sql", sql=BY_KEY)])
    final = answer_agent(
        "Сколько строк продаж по товарам?", llm, BUNDLE, load_db_settings()
    )
    assert final.status == "ok"
    assert len(final.steps) == 2
    assert "item_name без item_key" in final.steps[0].feedback
    assert final.warnings == []


@needs_db
def test_same_sql_after_warning_is_accepted():
    llm = FakeLlm([reply("sql", sql=BY_NAME), reply("sql", sql=BY_NAME)])
    final = answer_agent(
        "Сколько строк продаж по товарам?", llm, BUNDLE, load_db_settings()
    )
    assert final.status == "ok"
    assert len(final.steps) == 2
    assert final.warnings

@needs_db
def test_empty_filter_gets_value_hint_and_is_fixed():
    llm = FakeLlm([
        reply("sql", sql="SELECT item_key, item_name FROM synthetic.erp_products WHERE item_group = 'А'"),
        reply("sql", sql="SELECT item_key, item_name FROM synthetic.erp_products WHERE item_group = 'Группа А'"),
    ])
    final = answer_agent("Какие товары в группе А?", llm, BUNDLE, load_db_settings())
    assert final.status == "ok"
    assert len(final.rows) == 4
    assert "'Группа А'" in final.steps[0].feedback