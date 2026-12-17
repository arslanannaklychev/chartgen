"""Учебный адаптер модели без сети: отвечает на несколько заранее известных вопросов.

Включается переменной CHARTGEN_LLM=demo, чтобы сервис и smoke-test работали без ключа
провайдера. Это не модель: на остальные вопросы адаптер просит выбрать вопрос из списка.
"""
import re

from chartgen.llm import LlmReply

DEMO_SQL = {
    "Сколько всего товаров в каталоге?":
        "SELECT count(*) AS products FROM synthetic.erp_products",
    "Сколько товаров в каждой группе?":
        "SELECT item_group, count(*) AS products FROM synthetic.erp_products "
        "GROUP BY item_group ORDER BY item_group",
    "Какая выручка была в январе 2026 года?":
        "SELECT sum(line_revenue) AS revenue FROM synthetic.erp_sale_lines "
        "WHERE operation_day BETWEEN '2026-01-01' AND '2026-01-31'",
}
QUESTION = re.compile(r"<question>\n(.*)\n</question>", re.DOTALL)
TABLE = {"type": "table", "x": None, "y": None}

class DemoLlm:
    """Отвечает в том же формате, что и настоящая модель, но без сети и без расходов."""

    model = "demo"

    def complete(self, messages: list[dict], schema: dict, schema_name: str = "answer") -> LlmReply:
        match = QUESTION.search(messages[1]["content"])
        question = match.group(1).strip() if match else ""
        sql = DEMO_SQL.get(question)
        if sql:
            data = {"action": "sql", "sql": sql,
                    "message": "Демо-режим: заранее подготовленный запрос.", "chart": TABLE}
        else:
            data = {"action": "clarify", "sql": None,
                    "message": "Демо-режим без модели. Доступные вопросы: " + " | ".join(DEMO_SQL),
                    "chart": TABLE}
        return LlmReply(data=data, model=self.model, prompt_tokens=0,
                        completion_tokens=0, latency_s=0.0, cost_rub=0.0)