"""Адаптер языковой модели: настоящий (OpenAI-совместимый API) и подменный для тестов."""
import json
import time
from dataclasses import dataclass

import openai

from chartgen.config import LlmSettings


class LlmError(Exception):
    """Сбой провайдера: таймаут, сеть, отказ API или ответ не по схеме."""


@dataclass
class LlmReply:
    data: dict
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    cost_rub: float | None = None


class OpenAiCompatibleLlm:
    """Вызывает модель через OpenAI-совместимый API и требует ответ строго по JSON-схеме."""

    def __init__(self, settings: LlmSettings):
        self.settings = settings
        self.client = openai.OpenAI(
            base_url=settings.base_url,
            api_key=settings.api_key,
            timeout=settings.timeout_s,
            max_retries=1,
        )

    def complete(self, messages: list[dict], schema: dict, schema_name: str = "answer") -> LlmReply:
        params = {
            "model": self.settings.model,
            "messages": messages,
            "max_completion_tokens": self.settings.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "strict": True, "schema": schema},
            },
        }
        if self.settings.reasoning_effort:
            params["reasoning_effort"] = self.settings.reasoning_effort

        started = time.perf_counter()
        try:
            response = self.client.chat.completions.create(**params)
        except openai.APITimeoutError as exc:
            raise LlmError("Модель не ответила вовремя") from exc
        except openai.APIError as exc:
            status = getattr(exc, "status_code", None)
            raise LlmError(f"Ошибка провайдера модели: {type(exc).__name__}, HTTP {status}") from exc
        latency = time.perf_counter() - started

        text = response.choices[0].message.content or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LlmError("Модель вернула ответ не в формате JSON") from exc

        usage = response.usage
        return LlmReply(
            data=data,
            model=response.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
            latency_s=round(latency, 3),
            cost_rub=getattr(usage, "cost_rub", None),
        )


class FakeLlm:
    """Подменная модель для тестов и CI: без сети, отдаёт заранее заданные ответы по очереди."""

    def __init__(self, replies: list[dict]):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def complete(self, messages: list[dict], schema: dict, schema_name: str = "answer") -> LlmReply:
        self.calls.append(messages)
        if not self.replies:
            raise LlmError("FakeLlm: заданные ответы закончились")
        return LlmReply(
            data=self.replies.pop(0),
            model="fake",
            prompt_tokens=0,
            completion_tokens=0,
            latency_s=0.0,
        )