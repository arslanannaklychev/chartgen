"""Агент: модель пишет SQL, инструмент run_sql проверяет и выполняет, модель исправляет по сводке."""

import json
import time

from chartgen.config import DbSettings
from chartgen.core import (
    AnswerError,
    AskResult,
    Step,
    call_model,
    fill_success,
    question_problem,
    run_sql_tool,
)
from chartgen.prompts import PromptBundle, first_messages

MODE = "agent"
MAX_ATTEMPTS = 3


def answer_agent(
    question: str,
    llm,
    bundle: PromptBundle,
    db_settings: DbSettings,
    max_attempts: int = MAX_ATTEMPTS,
) -> AskResult:
    started = time.perf_counter()
    final = _answer(question, llm, bundle, db_settings, max_attempts)
    final.latency_s = round(time.perf_counter() - started, 3)
    return final


def _same_sql(a: str | None, b: str | None) -> bool:
    return (
        a is not None and b is not None and " ".join(a.split()) == " ".join(b.split())
    )


def _answer(
    question: str, llm, bundle: PromptBundle, db_settings: DbSettings, max_attempts: int
) -> AskResult:
    final = AskResult(
        status="error",
        message="",
        mode=MODE,
        prompt_version=bundle.version,
        prompt_sha=bundle.sha256,
    )
    problem = question_problem(question)
    if problem:
        final.message = problem
        return final

    messages = first_messages(bundle, question)
    previous_sql = None
    for attempt in range(1, max_attempts + 1):
        step = Step(attempt=attempt)
        final.steps.append(step)
        try:
            answer = call_model(llm, messages, step)
        except AnswerError as exc:
            final.message = f"Модель не дала ответа: {exc}"
            return final

        if answer.action != "sql":
            final.status = (
                "refused" if answer.action == "refuse" else "needs_clarification"
            )
            final.message = answer.message
            return final

        final.sql = answer.sql
        outcome = run_sql_tool(answer.sql, db_settings, step, with_hints=True)
        last_attempt = attempt == max_attempts
        insists = _same_sql(answer.sql, previous_sql)
        if outcome.ok and (not outcome.summary.warnings or insists or last_attempt):
            return fill_success(final, answer, outcome)

        previous_sql = answer.sql
        messages.append(
            {
                "role": "assistant",
                "content": json.dumps(answer.model_dump(), ensure_ascii=False),
            }
        )
        messages.append(
            {
                "role": "user",
                "content": "Результат проверки запроса (сообщение ChartGen):\n"
                + outcome.feedback(),
            }
        )

    final.status = "limit_reached"
    final.message = (
        f"Не удалось получить корректный результат за {max_attempts} попытки. "
        f"Последняя проблема: {final.steps[-1].feedback}"
    )
    return final
