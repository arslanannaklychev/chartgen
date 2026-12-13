"""Общие части baseline и агента: вызов модели, SQL-инструмент, итог ответа."""

from dataclasses import dataclass, field

from pydantic import ValidationError

from chartgen.checks import ResultSummary, summarize
from chartgen.config import DbSettings
from chartgen.db import QueryResult, run_query
from chartgen.hints import value_hints
from chartgen.llm import LlmError
from chartgen.schemas import ANSWER_SCHEMA, ModelAnswer
from chartgen.sql_guard import GuardVerdict, check_sql

MAX_QUESTION_CHARS = 1000


class AnswerError(Exception):
    """Модель недоступна или ответила не по формату."""


def question_problem(question: str) -> str | None:
    if not question or not question.strip():
        return "Пустой вопрос"
    if len(question) > MAX_QUESTION_CHARS:
        return f"Вопрос длиннее {MAX_QUESTION_CHARS} символов"
    return None


@dataclass
class Step:
    attempt: int
    action: str = ""
    sql: str | None = None
    guard_reason: str = ""
    feedback: str = ""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_rub: float | None = None
    llm_latency_s: float = 0.0
    db_latency_s: float = 0.0


@dataclass
class AskResult:
    status: str
    message: str
    mode: str
    prompt_version: str
    prompt_sha: str
    sql: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    truncated: bool = False
    chart: dict | None = None
    warnings: list[str] = field(default_factory=list)
    steps: list[Step] = field(default_factory=list)
    latency_s: float = 0.0

    @property
    def model(self) -> str:
        return next((s.model for s in self.steps if s.model), "")

    @property
    def prompt_tokens(self) -> int:
        return sum(s.prompt_tokens for s in self.steps)

    @property
    def completion_tokens(self) -> int:
        return sum(s.completion_tokens for s in self.steps)

    @property
    def cost_rub(self) -> float | None:
        costs = [s.cost_rub for s in self.steps if s.cost_rub is not None]
        return round(sum(costs), 6) if costs else None


def call_model(llm, messages: list[dict], step: Step) -> ModelAnswer:
    try:
        reply = llm.complete(messages, ANSWER_SCHEMA, "chartgen_answer")
    except LlmError as exc:
        raise AnswerError(str(exc)) from exc
    step.model = reply.model
    step.prompt_tokens = reply.prompt_tokens
    step.completion_tokens = reply.completion_tokens
    step.cost_rub = reply.cost_rub
    step.llm_latency_s = reply.latency_s
    try:
        answer = ModelAnswer.model_validate(reply.data)
    except ValidationError as exc:
        raise AnswerError("Ответ модели не соответствует формату") from exc
    step.action = answer.action
    step.sql = answer.sql
    return answer


@dataclass
class ToolOutcome:
    verdict: GuardVerdict
    result: QueryResult | None = None
    summary: ResultSummary | None = None

    @property
    def ok(self) -> bool:
        return self.verdict.ok and self.result is not None and self.result.ok

    def feedback(self) -> str:
        if not self.verdict.ok:
            return f"Запрос отклонён проверкой: {self.verdict.reason}"
        return self.summary.as_feedback()


def run_sql_tool(
    sql: str | None, db_settings: DbSettings, step: Step, with_hints: bool = False
) -> ToolOutcome:
    verdict = check_sql(sql or "")
    step.guard_reason = verdict.reason
    if not verdict.ok:
        outcome = ToolOutcome(verdict)
    else:
        result = run_query(sql, db_settings)
        step.db_latency_s = result.latency_s
        summary = summarize(sql, result)
        if with_hints and summary.ok and summary.row_count == 0:
            summary.hints = value_hints(sql, db_settings)
        outcome = ToolOutcome(verdict, result, summary)
    step.feedback = outcome.feedback()
    return outcome


def fill_success(
    final: AskResult, answer: ModelAnswer, outcome: ToolOutcome
) -> AskResult:
    final.status = "ok"
    final.message = answer.message
    final.sql = answer.sql
    final.chart = answer.chart.model_dump()
    final.columns = outcome.result.columns
    final.rows = outcome.result.rows
    final.truncated = outcome.result.truncated
    final.warnings = outcome.summary.warnings
    return final
