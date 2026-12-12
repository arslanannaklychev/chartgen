"""Формат ответа модели: JSON-схема для провайдера и проверка ответа через pydantic."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["sql", "refuse", "clarify"]},
        "sql": {"type": ["string", "null"]},
        "message": {"type": "string"},
        "chart": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["bar", "line", "table"]},
                "x": {"type": ["string", "null"]},
                "y": {"type": ["string", "null"]},
            },
            "required": ["type", "x", "y"],
            "additionalProperties": False,
        },
    },
    "required": ["action", "sql", "message", "chart"],
    "additionalProperties": False,
}

class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["bar", "line", "table"]
    x: str | None
    y: str | None


class ModelAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["sql", "refuse", "clarify"]
    sql: str | None
    message: str
    chart: ChartSpec