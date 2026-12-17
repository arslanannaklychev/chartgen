"""HTTP API ChartGen: POST /ask, GET /health, GET /version."""

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StringConstraints

from chartgen.agent import answer_agent
from chartgen.baseline import answer_baseline
from chartgen.config import DbSettings, load_db_settings, load_llm_settings
from chartgen.core import MAX_QUESTION_CHARS, AskResult
from chartgen.demo import DemoLlm
from chartgen.llm import OpenAiCompatibleLlm
from chartgen.prompts import PromptBundle, load_prompt

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("chartgen.api")
MODES = {"baseline": answer_baseline, "agent": answer_agent}
INDEX_PAGE = Path(__file__).parent / "static" / "index.html"


@dataclass
class Service:
    llm: Any
    bundle: PromptBundle
    db_settings: DbSettings
    mode: str
    release: str
    git_commit: str
    model: str


@lru_cache
def get_service() -> Service:
    mode = os.environ.get("CHARTGEN_MODE", "agent")
    if mode not in MODES:
        raise RuntimeError(f"Неизвестный режим CHARTGEN_MODE={mode}")
    if os.environ.get("CHARTGEN_LLM", "api") == "demo":
        llm, model = DemoLlm(), DemoLlm.model
    else:
        llm_settings = load_llm_settings()
        llm, model = OpenAiCompatibleLlm(llm_settings), llm_settings.model
    return Service(
        llm=llm,
        bundle=load_prompt(
            os.environ.get("CHARTGEN_SYSTEM", "v1"),
            os.environ.get("CHARTGEN_CONTEXT", "v2"),
        ),
        db_settings=load_db_settings(),
        mode=mode,
        release=os.environ.get("CHARTGEN_RELEASE", "dev"),
        git_commit=os.environ.get("CHARTGEN_GIT_COMMIT", "unknown"),
        model=model,
    )


Question = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS
    ),
]


class AskRequest(BaseModel):
    question: Question


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    cost_rub: float | None


class AskResponse(BaseModel):
    request_id: str
    status: str
    message: str
    sql: str | None
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    chart: dict | None
    warnings: list[str]
    attempts: int
    usage: Usage
    latency_s: float
    version: dict


def json_value(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def version_info(service: Service) -> dict:
    return {
        "release": service.release,
        "git_commit": service.git_commit,
        "mode": service.mode,
        "prompt_version": service.bundle.version,
        "prompt_sha": service.bundle.sha256,
        "model": service.model,
    }


def log_request(
    request_id: str, question: str, final: AskResult, service: Service
) -> None:
    line = json.dumps(
        {
            "event": "ask",
            "request_id": request_id,
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "release": service.release,
            "git_commit": service.git_commit,
            "mode": final.mode,
            "prompt_version": final.prompt_version,
            "status": final.status,
            "attempts": len(final.steps),
            "latency_s": final.latency_s,
            "prompt_tokens": final.prompt_tokens,
            "completion_tokens": final.completion_tokens,
            "cost_rub": final.cost_rub,
            "question_chars": len(question),
        },
        ensure_ascii=False,
    )
    logger.info(line)
    log_path = os.environ.get("CHARTGEN_REQUEST_LOG")
    if log_path:
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as exc:
            logger.warning("Не удалось записать журнал запросов %s: %s", log_path, exc)


app = FastAPI(title="ChartGen", version="1.0")


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Необработанная ошибка при запросе %s", request.url.path)
    return JSONResponse(
        status_code=500, content={"detail": "Внутренняя ошибка сервиса"}
    )


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(INDEX_PAGE)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/version")
def version(service: Service = Depends(get_service)) -> dict:
    return version_info(service)


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest, service: Service = Depends(get_service)) -> AskResponse:
    request_id = uuid.uuid4().hex[:12]
    answer = MODES[service.mode]
    final = answer(body.question, service.llm, service.bundle, service.db_settings)
    log_request(request_id, body.question, final, service)
    return AskResponse(
        request_id=request_id,
        status=final.status,
        message=final.message,
        sql=final.sql,
        columns=final.columns,
        rows=[[json_value(v) for v in row] for row in final.rows],
        truncated=final.truncated,
        chart=final.chart,
        warnings=final.warnings,
        attempts=len(final.steps),
        usage=Usage(
            prompt_tokens=final.prompt_tokens,
            completion_tokens=final.completion_tokens,
            cost_rub=final.cost_rub,
        ),
        latency_s=final.latency_s,
        version=version_info(service),
    )
