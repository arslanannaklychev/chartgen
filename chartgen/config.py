"""Настройки ChartGen из переменных окружения."""
import os
from dataclasses import dataclass, field
# Версия синтетического набора в БД (database/seed.sql). Логин приложения не читает
# служебную схему chartgen_meta, поэтому версия задана здесь и меняется вместе с seed.sql.
DATASET_VERSION = "erp-stock-v2"

def _require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"Не задана переменная окружения {name}")
    return value


@dataclass(frozen=True)
class DbSettings:
    host: str
    port: int
    name: str
    user: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class LlmSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    timeout_s: float = 30.0
    max_tokens: int = 800
    reasoning_effort: str | None = None


def load_db_settings() -> DbSettings:
    return DbSettings(
        host=os.environ.get("CHARTGEN_DB_HOST", "db"),
        port=int(os.environ.get("CHARTGEN_DB_PORT", "5432")),
        name=os.environ.get("CHARTGEN_DB_NAME", "chartgen_synthetic"),
        user=os.environ.get("CHARTGEN_DB_USER", "chartgen_app"),
        password=_require("CHARTGEN_APP_DB_PASSWORD"),
    )


def load_llm_settings() -> LlmSettings:
    return LlmSettings(
        base_url=os.environ.get("LLM_BASE_URL", "https://api.proxyapi.ru/v1"),
        model=os.environ.get("LLM_MODEL", "qwen/qwen3.8-flash"),
        api_key=_require("LLM_API_KEY"),
        timeout_s=float(os.environ.get("LLM_TIMEOUT_S", "30")),
        max_tokens=int(os.environ.get("LLM_MAX_TOKENS", "800")),
        reasoning_effort=os.environ.get("LLM_REASONING_EFFORT", "none") or None,
    )