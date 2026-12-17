import os

import pytest
from fastapi.testclient import TestClient

from chartgen.api import Service, app, get_service
from chartgen.config import DbSettings, load_db_settings
from chartgen.llm import FakeLlm
from chartgen.prompts import load_prompt

NO_DB = DbSettings(host="nowhere", port=5432, name="x", user="x", password="x")
needs_db = pytest.mark.skipif(
    not os.environ.get("CHARTGEN_APP_DB_PASSWORD"), reason="нужна база"
)


def reply(action, sql=None, message="Тест"):
    return {
        "action": action,
        "sql": sql,
        "message": message,
        "chart": {"type": "table", "x": None, "y": None},
    }


def make_client(replies, db_settings=NO_DB):
    llm = FakeLlm(replies)
    service = Service(
        llm=llm,
        bundle=load_prompt("v1", "v2"),
        db_settings=db_settings,
        mode="agent",
        release="test",
        git_commit="abc123",
        model="fake",
    )
    app.dependency_overrides[get_service] = lambda: service
    return TestClient(app), llm


def teardown_function():
    app.dependency_overrides.clear()


def test_health():
    client, _ = make_client([])
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version():
    client, _ = make_client([])
    data = client.get("/version").json()
    assert data["release"] == "test"
    assert data["git_commit"] == "abc123"
    assert data["prompt_version"] == "system_v1+context_v2"


@pytest.mark.parametrize("payload", [{"question": "   "}, {}, {"question": "а" * 1001}])
def test_bad_input_is_rejected_without_model_call(payload):
    client, llm = make_client([])
    response = client.post("/ask", json=payload)
    assert response.status_code == 422
    assert llm.calls == []


def test_refusal_has_request_id_and_version():
    client, _ = make_client([reply("refuse", message="Не по теме")])
    data = client.post("/ask", json={"question": "Напиши стихи"}).json()
    assert data["status"] == "refused"
    assert len(data["request_id"]) == 12
    assert data["version"]["release"] == "test"
    assert data["sql"] is None


@needs_db
def test_ask_returns_rows():
    client, _ = make_client(
        [reply("sql", sql="SELECT count(*) AS products FROM synthetic.erp_products")],
        db_settings=load_db_settings(),
    )
    data = client.post("/ask", json={"question": "Сколько товаров?"}).json()
    assert data["status"] == "ok"
    assert data["columns"] == ["products"]
    assert data["rows"] == [[17]]


def test_index_page_is_served():
    client, llm = make_client([])
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "ChartGen" in response.text
    assert llm.calls == []


def test_log_file_error_does_not_break_answer(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "CHARTGEN_REQUEST_LOG", str(tmp_path / "missing" / "requests.jsonl")
    )
    client, _ = make_client([reply("refuse", message="Не по теме")])
    response = client.post("/ask", json={"question": "Напиши стихи"})
    assert response.status_code == 200
    assert response.json()["status"] == "refused"
