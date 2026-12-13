import pytest
import sqlglot
from pydantic import ValidationError
from sqlglot import exp

from chartgen.prompts import PROMPTS_DIR, first_messages, load_prompt
from chartgen.schemas import ModelAnswer


def test_prompt_v1_loads_with_hash():
    bundle = load_prompt("v1", "v1")
    assert bundle.version == "system_v1+context_v1"
    assert len(bundle.sha256) == 12
    assert "synthetic.erp_products" in bundle.text


def test_question_is_wrapped_as_data():
    messages = first_messages(load_prompt(), "Сколько товаров?")
    assert messages[0]["role"] == "system"
    assert "<question>\nСколько товаров?\n</question>" in messages[1]["content"]


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_context_lists_every_column_of_schema(version):
    schema_sql = (PROMPTS_DIR.parent / "database" / "schema.sql").read_text(
        encoding="utf-8"
    )
    context = (PROMPTS_DIR / f"context_{version}.md").read_text(encoding="utf-8")
    for statement in sqlglot.parse(schema_sql, read="postgres"):
        table = statement.find(exp.Table)
        if table is None or table.db != "synthetic":
            continue
        assert f"synthetic.{table.name}" in context
        for column in statement.find_all(exp.ColumnDef):
            assert column.name in context, f"{table.name}.{column.name} нет в контексте"


def test_valid_answer_passes():
    answer = ModelAnswer.model_validate(
        {
            "action": "sql",
            "sql": "SELECT 1",
            "message": "Тест",
            "chart": {"type": "table", "x": None, "y": None},
        }
    )
    assert answer.action == "sql"
    assert answer.chart.type == "table"


@pytest.mark.parametrize(
    "bad",
    [
        {
            "action": "drop",
            "sql": None,
            "message": "",
            "chart": {"type": "table", "x": None, "y": None},
        },
        {
            "action": "sql",
            "sql": "SELECT 1",
            "message": "",
            "chart": {"type": "pie", "x": None, "y": None},
        },
        {
            "action": "sql",
            "sql": "SELECT 1",
            "message": "",
            "chart": {"type": "table", "x": None, "y": None},
            "extra": 1,
        },
    ],
)
def test_invalid_answer_is_rejected(bad):
    with pytest.raises(ValidationError):
        ModelAnswer.model_validate(bad)
