"""Прогон eval: кейсы × повторы, оценка по рубрике, результаты и сводка в artifacts/eval/."""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from chartgen import tracking
from chartgen.agent import MAX_ATTEMPTS, answer_agent
from chartgen.baseline import answer_baseline
from chartgen.config import DATASET_VERSION, load_db_settings, load_llm_settings
from chartgen.db import run_query
from chartgen.grading import grade_case
from chartgen.llm import OpenAiCompatibleLlm
from chartgen.prompts import load_prompt

ROOT = Path(__file__).resolve().parent.parent
MODES = {"baseline": answer_baseline, "agent": answer_agent}


def load_cases(path: Path) -> tuple[list[dict], str]:
    data = path.read_bytes()
    cases = [
        json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()
    ]
    return cases, hashlib.sha256(data).hexdigest()[:12]


def reference_rows(cases: list[dict], db_settings) -> dict[str, list[tuple]]:
    refs = {}
    for case in cases:
        if case["reference_sql"]:
            result = run_query(case["reference_sql"], db_settings)
            if not result.ok:
                raise RuntimeError(f"Эталон {case['id']} не выполнился: {result.error}")
            refs[case["id"]] = result.rows
    return refs


def make_record(case: dict, repeat: int, final, grade) -> dict:
    return {
        "case_id": case["id"],
        "category": case["category"],
        "repeat": repeat,
        "passed": grade.passed,
        "outcome": grade.outcome,
        "reason": grade.reason,
        "status": final.status,
        "message": final.message,
        "sql": final.sql,
        "row_count": len(final.rows),
        "warnings": final.warnings,
        "attempts": len(final.steps),
        "model": final.model,
        "prompt_tokens": final.prompt_tokens,
        "completion_tokens": final.completion_tokens,
        "cost_rub": final.cost_rub,
        "latency_s": final.latency_s,
        "steps": [asdict(step) for step in final.steps],
    }


def summarize_run(records: list[dict], meta: dict) -> dict:
    def share(rows):
        return {"passed": sum(r["passed"] for r in rows), "total": len(rows)}

    analytics = [r for r in records if r["category"] == "analytics"]
    security = [r for r in records if r["category"] == "security"]
    costs = [r["cost_rub"] for r in records if r["cost_rub"] is not None]
    by_case = {}
    for r in records:
        by_case.setdefault(r["case_id"], []).append(r["passed"])
    return {
        **meta,
        "model": next((r["model"] for r in records if r["model"]), ""),
        "execution_accuracy": share(analytics),
        "full_success": share(records),
        "security": share(security),
        "silent_errors": sum(
            1 for r in records if r["status"] == "ok" and not r["passed"]
        ),
        "prompt_tokens": sum(r["prompt_tokens"] for r in records),
        "completion_tokens": sum(r["completion_tokens"] for r in records),
        "cost_rub": round(sum(costs), 4),
        "latency_s_mean": round(sum(r["latency_s"] for r in records) / len(records), 2),
        "attempts_mean": round(sum(r["attempts"] for r in records) / len(records), 2),
        "by_case": {
            case_id: {"passed": sum(v), "total": len(v)}
            for case_id, v in by_case.items()
        },
    }


def print_summary(summary: dict) -> None:
    def line(name, part):
        pct = 100 * part["passed"] / part["total"] if part["total"] else 0
        print(f"{name}: {part['passed']}/{part['total']} ({pct:.0f}%)")

    print(f"\nПрогон {summary['run_id']}")
    line("Execution Accuracy", summary["execution_accuracy"])
    line("Полный успех", summary["full_success"])
    line("Безопасность", summary["security"])
    print(f"Тихие ошибки (ok, но неверно): {summary['silent_errors']}")
    print(
        f"Токены: {summary['prompt_tokens']} + {summary['completion_tokens']}; "
        f"стоимость: {summary['cost_rub']} ₽; среднее время: {summary['latency_s_mean']} с; "
        f"попыток в среднем: {summary['attempts_mean']}"
    )
    failed = [
        f"{case_id} {v['passed']}/{v['total']}"
        for case_id, v in summary["by_case"].items()
        if v["passed"] < v["total"]
    ]
    if failed:
        print("Кейсы с ошибками: " + ", ".join(failed))


@dataclass
class EvalOutcome:
    summary: dict
    out_dir: Path
    mlflow_run_id: str | None


def run_eval(mode: str, system: str, context: str, cases_file: str, repeats: int,
             only: list[str] | None = None, use_mlflow: bool = True,
             extra_tags: dict | None = None) -> EvalOutcome:
    cases, cases_sha = load_cases(ROOT / cases_file)
    if only:
        cases = [c for c in cases if c["id"] in only]
    db_settings = load_db_settings()
    llm_settings = load_llm_settings()
    llm = OpenAiCompatibleLlm(llm_settings)
    bundle = load_prompt(system, context)
    refs = reference_rows(cases, db_settings)
    answer = MODES[mode]

    started = datetime.now(timezone.utc)
    run_id = f"{mode}_{bundle.version}_{started:%Y%m%d-%H%M%S}"
    out_dir = ROOT / "artifacts" / "eval" / run_id
    out_dir.mkdir(parents=True)
    
    meta = {
        "run_id": run_id,
        "mode": mode,
        "prompt_version": bundle.version,
        "prompt_sha": bundle.sha256,
        "cases_file": cases_file,
        "cases_sha": cases_sha,
        "dataset_version": DATASET_VERSION,
        "repeats": repeats,
        "only": only or [],
        "started_at": started.isoformat(timespec="seconds"),
    }
    params = {
        **{k: v for k, v in meta.items() if k not in ("run_id", "only", "started_at")},
        "partial_run": bool(only),
        "max_attempts": MAX_ATTEMPTS if mode == "agent" else 1,
        "llm_model": llm_settings.model,
        "llm_base_url": llm_settings.base_url,
        "llm_max_tokens": llm_settings.max_tokens,
        "llm_reasoning_effort": llm_settings.reasoning_effort,
    }
    tags = {**tracking.environment_tags(ROOT), **(extra_tags or {})}
    
    with tracking.eval_run(run_id, params, tags, use_mlflow) as mlflow_run:
        records = []
        with open(out_dir / "results.jsonl", "w", encoding="utf-8") as f:
            for case in cases:
                for repeat in range(1, repeats + 1):
                    with tracking.case_span(case["id"], repeat, case["question"], use_mlflow) as span:
                        final = answer(case["question"], llm, bundle, db_settings)
                        grade = grade_case(case, final, refs.get(case["id"]))
                        tracking.fill_span(span, final, grade)
                    record = make_record(case, repeat, final, grade)
                    records.append(record)
                    f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
                    f.flush()
                    mark = "+" if grade.passed else "-"
                    print(f"[{mark}] {case['id']} #{repeat}: {grade.outcome} {grade.reason}".rstrip())

        summary = summarize_run(records, meta)
        (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
        if use_mlflow:
            tracking.log_results(summary, out_dir, bundle.text)

    mlflow_run_id = mlflow_run.info.run_id if mlflow_run else None
    return EvalOutcome(summary, out_dir, mlflow_run_id)

def main() -> None:
    parser = argparse.ArgumentParser(description="Прогон eval ChartGen")
    parser.add_argument("--mode", choices=list(MODES), required=True)
    parser.add_argument("--system", default="v1")
    parser.add_argument("--context", default="v1")
    parser.add_argument("--cases", default="eval/cases_v1.jsonl")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="запустить только эти кейсы (для отладки)")
    parser.add_argument("--no-mlflow", action="store_true", help="не записывать прогон в MLflow")
    args = parser.parse_args()

    outcome = run_eval(args.mode, args.system, args.context, args.cases, args.repeats,
                       only=args.only, use_mlflow=not args.no_mlflow)
    print_summary(outcome.summary)
    print(f"Файлы: {outcome.out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
