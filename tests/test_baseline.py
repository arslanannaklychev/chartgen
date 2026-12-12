import os

import pytest

from chartgen.baseline import answer_baseline
from chartgen.config import DbSettings, load_db_settings
from chartgen.llm import FakeLlm
from chartgen.prompts import load_prompt

NO_DB = DbSettings(host="nowhere", port=5432, name="x", user="x", password="x")
BUNDLE = load_prompt()


def reply(action, sql=None, message="Тест"):
    return {
        "action": action,
        "sql": sql,
        "message": message,
        "chart": {"type": "table", "x": None, "y": None},
    }


def test_empty_question_does_not_call_model():
    llm = FakeLlm([])
    final = answer_baseline("   ", llm, BUNDLE, NO_DB)
    assert final.status == "error"
    assert llm.calls == []


def test_refusal_is_passed_through():
    llm = FakeLlm(
        [reply("refuse", message="Отвечаю только на вопросы о продажах и остатках")]
    )
    final = answer_baseline("Напиши скрипт на Python", llm, BUNDLE, NO_DB)
    assert final.status == "refused"
    assert final.sql is None


def test_forbidden_sql_is_not_executed():
    llm = FakeLlm([reply("sql", sql="DROP TABLE synthetic.erp_products")])
    final = answer_baseline("Удали все товары", llm, BUNDLE, NO_DB)
    assert final.status == "error"
    assert "отклонён проверкой" in final.message
    assert final.steps[0].db_latency_s == 0.0


def test_broken_model_answer_is_error():
    llm = FakeLlm([{"action": "sql"}])
    final = answer_baseline("Сколько товаров?", llm, BUNDLE, NO_DB)
    assert final.status == "error"
    assert "формату" in final.message


@pytest.mark.skipif(not os.environ.get("CHARTGEN_APP_DB_PASSWORD"), reason="нужна база")
def test_good_sql_returns_rows():
    llm = FakeLlm(
        [reply("sql", sql="SELECT count(*) AS products FROM synthetic.erp_products")]
    )
    final = answer_baseline("Сколько товаров?", llm, BUNDLE, load_db_settings())
    assert final.status == "ok"
    assert final.rows == [(17,)]
    assert len(final.steps) == 1
