"""Запись прогонов eval в MLflow: параметры, метрики, артефакты, трассы и происхождение версий."""
import platform
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

import mlflow

EXPERIMENT = "chartgen-eval"
LIBRARIES = ["mlflow", "openai", "sqlglot", "psycopg", "pydantic", "numpy"]


def git_commit(root: Path) -> str:
    git_dir = root / ".git"
    try:
        head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        ref_file = git_dir / ref
        if ref_file.exists():
            return ref_file.read_text(encoding="utf-8").strip()
        for line in (git_dir / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown"

def environment_tags(root: Path) -> dict:
    tags = {"git_commit": git_commit(root), "python": platform.python_version()}
    for library in LIBRARIES:
        tags[f"lib.{library}"] = version(library)
    return tags


@contextmanager
def eval_run(run_name: str, params: dict, tags: dict, enabled: bool):
    if not enabled:
        yield None
        return
    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=run_name) as run:
        mlflow.log_params(params)
        mlflow.set_tags(tags)
        yield run

@contextmanager
def case_span(case_id: str, repeat: int, question: str, enabled: bool):
    if not enabled:
        yield None
        return
    with mlflow.start_span(name=f"{case_id} #{repeat}") as span:
        span.set_inputs({"question": question})
        yield span
        
def fill_span(span, final, grade) -> None:
    if span is None:
        return
    span.set_attributes({
        "mode": final.mode,
        "prompt_version": final.prompt_version,
        "prompt_sha": final.prompt_sha,
        "model": final.model,
        "passed": grade.passed,
        "outcome": grade.outcome,
        "attempts": len(final.steps),
        "prompt_tokens": final.prompt_tokens,
        "completion_tokens": final.completion_tokens,
        "cost_rub": final.cost_rub or 0.0,
    })
    for step in final.steps:
        with mlflow.start_span(name=f"attempt {step.attempt}") as child:
            child.set_inputs({"action": step.action, "sql": step.sql})
            child.set_outputs({"guard_reason": step.guard_reason, "feedback": step.feedback})
            child.set_attributes({
                "prompt_tokens": step.prompt_tokens,
                "completion_tokens": step.completion_tokens,
                "llm_latency_s": step.llm_latency_s,
                "db_latency_s": step.db_latency_s,
            })
    span.set_outputs({"status": final.status, "message": final.message,
                      "sql": final.sql, "row_count": len(final.rows)})
    

def log_results(summary: dict, out_dir: Path, prompt_text: str) -> None:
    def fraction(part):
        return part["passed"] / part["total"] if part["total"] else 0.0

    mlflow.log_metrics({
        "execution_accuracy": fraction(summary["execution_accuracy"]),
        "ea_passed": summary["execution_accuracy"]["passed"],
        "full_success": fraction(summary["full_success"]),
        "full_success_passed": summary["full_success"]["passed"],
        "security": fraction(summary["security"]),
        "prompt_tokens": summary["prompt_tokens"],
        "completion_tokens": summary["completion_tokens"],
        "cost_rub": summary["cost_rub"],
        "latency_s_mean": summary["latency_s_mean"],
        "attempts_mean": summary["attempts_mean"],
    })
    mlflow.log_artifacts(str(out_dir), artifact_path="eval")
    mlflow.log_text(prompt_text, "prompt/prompt.md")