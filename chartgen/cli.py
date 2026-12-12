"""Командная строка: задать вопрос и посмотреть ответ, SQL, результат и расход."""

import argparse

from chartgen.agent import answer_agent
from chartgen.baseline import answer_baseline
from chartgen.config import load_db_settings, load_llm_settings
from chartgen.core import AskResult
from chartgen.llm import OpenAiCompatibleLlm
from chartgen.prompts import load_prompt

MAX_PRINT_ROWS = 20


def main() -> None:
    parser = argparse.ArgumentParser(description="Задать вопрос ChartGen")
    parser.add_argument("question", help="вопрос обычным языком")
    parser.add_argument("--mode", choices=["baseline", "agent"], default="baseline")
    parser.add_argument("--system", default="v1", help="версия системного промпта")
    parser.add_argument("--context", default="v1", help="версия контекста данных")
    args = parser.parse_args()

    llm = OpenAiCompatibleLlm(load_llm_settings())
    bundle = load_prompt(args.system, args.context)
    answer = answer_agent if args.mode == "agent" else answer_baseline
    final = answer(args.question, llm, bundle, load_db_settings())
    print_result(final)


def print_result(final: AskResult) -> None:
    print(f"Статус: {final.status}")
    print(f"Сообщение: {final.message}")
    if final.sql:
        print(f"SQL:\n{final.sql}")
    if final.columns:
        print("Результат:")
        print(" | ".join(final.columns))
        for row in final.rows[:MAX_PRINT_ROWS]:
            print(" | ".join("NULL" if value is None else str(value) for value in row))
        if len(final.rows) > MAX_PRINT_ROWS:
            print(f"... ещё {len(final.rows) - MAX_PRINT_ROWS} строк")
    if final.chart:
        print(f"График: {final.chart}")
    for warning in final.warnings:
        print(f"Предупреждение: {warning}")
    if len(final.steps) > 1:
        print("Шаги:")
        for step in final.steps:
            sql_line = " ".join((step.sql or "").split())
            print(f"  {step.attempt}. {step.action}: {sql_line}")
            print(f"     проверка: {step.feedback}")
    print(
        f"Режим: {final.mode}; промпт: {final.prompt_version} ({final.prompt_sha}); "
        f"модель: {final.model}; попыток: {len(final.steps)}; "
        f"токены: {final.prompt_tokens} + {final.completion_tokens}; "
        f"стоимость: {final.cost_rub} ₽; время: {final.latency_s} с"
    )


if __name__ == "__main__":
    main()
