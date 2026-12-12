import os

import pytest

from chartgen.baseline import answer_baseline
from chartgen.config import DbSettings, load_db_settings
from chartgen.llm import FakeLlm
from chartgen.prompts import load_prompt

NO_DB = DbSettings(host="nowhere", port=5432, name="x", user="x", password="x")
BUNDLE = load_prompt()


def reply(action, sql=None, message="Тест"):
    return {"action": action, "sql": sql, "message": message,
            "chart": {"type": "table", "x": None, "y": None}}
    
