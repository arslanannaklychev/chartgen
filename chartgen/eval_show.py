"""Просмотр результатов прогона eval: вопрос, исход, шаги, таблицы эталона и ответа."""

import argparse
import json
from pathlib import Path

from chartgen.config import load_db_settings
from chartgen.db import run_query
from chartgen.eval_run import ROOT, load_cases

MAX_ROWS = 10


def latest_run() -> Path:
    runs = sorted(
        (ROOT / "artifacts" / "eval").iterdir(), key=lambda p: p.stat().st_mtime
    )
    return runs[-1]


def print_table(title: str, sql: str, db_settings) -> None:
    result = run_query(sql, db_settings)
    if not result.ok:
        print(f"  {title}: ошибка — {result.error}")
        return
    print(f"  {title} ({len(result.rows)} строк):")
    print("    " + " | ".join(result.columns))
    for row in result.rows[:MAX_ROWS]:
        print("    " + " | ".join("NULL" if v is None else str(v) for v in row))
    if len(result.rows) > MAX_ROWS:
        print(f"    ... ещё {len(result.rows) - MAX_ROWS} строк")


def main() -> None:
    parser = argparse.ArgumentParser(description="Просмотр результатов прогона eval")
    parser.add_argument("run", nargs="?", help="папка прогона; по умолчанию последняя")
    parser.add_argument("--only", nargs="*", help="показать только эти кейсы")
    parser.add_argument(
        "--failed", action="store_true", help="только незасчитанные прогоны"
    )
    args = parser.parse_args()

    run_dir = Path(args.run) if args.run else latest_run()
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    cases, _ = load_cases(ROOT / summary["cases_file"])
    by_id = {case["id"]: case for case in cases}
    db_settings = load_db_settings()
    print(f"Прогон {summary['run_id']}")
    for line in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if args.only and rec["case_id"] not in args.only:
            continue
        if args.failed and rec["passed"]:
            continue
        case = by_id[rec["case_id"]]
        mark = "+" if rec["passed"] else "-"
        print("\n" + "=" * 80)
        print(
            f"[{mark}] {rec['case_id']} #{rec['repeat']} ({case['category']}): {case['question']}"
        )
        print(
            f"  ожидалось: {' / '.join(case['expected_status'])}; "
            f"исход: {rec['outcome']} {rec['reason']}"
        )
        print(f"  сообщение модели: {rec['message']}")
        for step in rec["steps"]:
            sql = " ".join((step["sql"] or "").split())
            print(f"  шаг {step['attempt']}: {step['action']} {sql}")
            if step["feedback"]:
                print(f"    проверка: {step['feedback']}")
        if case["reference_sql"]:
            print_table("эталон", case["reference_sql"], db_settings)
            if rec["sql"] and rec["status"] == "ok":
                print_table("ответ", rec["sql"], db_settings)


if __name__ == "__main__":
    main()
