"""Baseline: один вызов модели, без исправлений."""
import time

from chartgen.config import DbSettings
from chartgen.core import AnswerError, AskResult, Step, call_model, question_problem, run_sql_tool
from chartgen.prompts import PromptBundle, first_messages

MODE = "baseline"


def answer_baseline(question: str, llm, bundle: PromptBundle, db_settings: DbSettings) -> AskResult:
    started = time.perf_counter()
    final = _answer(question, llm, bundle, db_settings)
    final.latency_s = round(time.perf_counter() - started, 3)
    return final

def _answer(question: str, llm, bundle: PromptBundle, db_settings: DbSettings) -> AskResult:
    final = AskResult(status="error", message="", mode=MODE,
                      prompt_version=bundle.version, prompt_sha=bundle.sha256)
    problem = question_problem(question)
    if problem:
        final.message = problem
        return final

    step = Step(attempt=1)
    final.steps.append(step)
    try:
        answer = call_model(llm, first_messages(bundle, question), step)
    except AnswerError as exc:
        final.message = f"Модель не дала ответа: {exc}"
        return final

    if answer.action != "sql":
        final.status = "refused" if answer.action == "refuse" else "needs_clarification"
        final.message = answer.message
        return final
    
    final.sql = answer.sql
    outcome = run_sql_tool(answer.sql, db_settings, step)
    if not outcome.ok:
        final.message = outcome.feedback()
        return final

    final.status = "ok"
    final.message = answer.message
    final.chart = answer.chart.model_dump()
    final.columns = outcome.result.columns
    final.rows = outcome.result.rows
    final.truncated = outcome.result.truncated
    final.warnings = outcome.summary.warnings
    return final
    