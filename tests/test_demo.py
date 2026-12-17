from chartgen.api import get_service
from chartgen.demo import DEMO_SQL, DemoLlm
from chartgen.prompts import first_messages, load_prompt
from chartgen.schemas import ModelAnswer
from chartgen.sql_guard import check_sql


def ask_demo(question):
    messages = first_messages(load_prompt("v1", "v2"), question)
    return DemoLlm().complete(messages, schema={})


def test_known_question_gets_prepared_sql():
    reply = ask_demo("Сколько всего товаров в каталоге?")
    answer = ModelAnswer.model_validate(reply.data)
    assert answer.action == "sql"
    assert answer.sql == DEMO_SQL["Сколько всего товаров в каталоге?"]
    assert reply.cost_rub == 0


def test_unknown_question_asks_to_choose():
    answer = ModelAnswer.model_validate(ask_demo("Сколько стоит Альфа?").data)
    assert answer.action == "clarify"
    assert "Сколько всего товаров в каталоге?" in answer.message


def test_demo_sql_passes_guard():
    for sql in DEMO_SQL.values():
        assert check_sql(sql).ok


def test_service_uses_demo_without_api_key(monkeypatch):
    monkeypatch.setenv("CHARTGEN_LLM", "demo")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("CHARTGEN_APP_DB_PASSWORD", "test")
    get_service.cache_clear()
    try:
        service = get_service()
        assert isinstance(service.llm, DemoLlm)
        assert service.model == "demo"
    finally:
        get_service.cache_clear()
