"""Проверка связи с моделью: один вопрос, ответ по JSON-схеме, токены, время, стоимость."""
import sys

from chartgen.config import load_llm_settings
from chartgen.llm import LlmError, OpenAiCompatibleLlm

SCHEMA = {
    "type": "object",
    "properties": {"sql": {"type": "string"}},
    "required": ["sql"],
    "additionalProperties": False,
}


def main() -> None:
    settings = load_llm_settings()
    print("Настройки:", settings)
    llm = OpenAiCompatibleLlm(settings)
    messages = [
        {"role": "system", "content": "Ты пишешь SQL для PostgreSQL. Ответ — JSON с полем sql."},
        {
            "role": "user",
            "content": "Таблица synthetic.erp_products (item_key text, item_group text, item_name text). "
            "Сколько товаров в каталоге?",
        },
    ]
    try:
        reply = llm.complete(messages, SCHEMA, "sql_only")
    except LlmError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        sys.exit(1)
    print("SQL:", reply.data["sql"])
    print(
        f"Модель: {reply.model}; токены: {reply.prompt_tokens} + {reply.completion_tokens}; "
        f"время: {reply.latency_s} с; стоимость: {reply.cost_rub} ₽"
    )


if __name__ == "__main__":
    main()