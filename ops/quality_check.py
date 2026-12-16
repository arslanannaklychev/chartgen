"""Сигнал качества после выпуска: контрольные вопросы к работающему API и сверка с эталоном."""

import argparse
import sys

import httpx

from chartgen.config import load_db_settings
from chartgen.db import run_query
from chartgen.eval_run import ROOT, load_cases
from chartgen.grading import results_match

CONTROL_CASES = ["A03", "A04", "A09", "A12", "A14"]
THRESHOLD = 4


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Контрольные вопросы к работающему API"
    )
    parser.add_argument("--api", default="http://api:8000")
    args = parser.parse_args()

    cases, _ = load_cases(ROOT / "eval" / "cases_v1.jsonl")
    controls = [c for c in cases if c["id"] in CONTROL_CASES]
    db_settings = load_db_settings()
    passed = 0
    release = "?"
    for case in controls:
        reference = run_query(case["reference_sql"], db_settings)
        response = httpx.post(
            f"{args.api}/ask", json={"question": case["question"]}, timeout=180
        )
        data = response.json()
        release = data["version"]["release"]
        rows = [tuple(row) for row in data["rows"]]
        ok = data["status"] == "ok" and results_match(
            reference.rows, rows, case["order_matters"]
        )
        passed += ok
        print(
            f"[{'+' if ok else '-'}] {case['id']}: {data['status']}, строк {len(rows)}"
        )

    verdict = (
        "НОРМА" if passed >= THRESHOLD else "ДЕГРАДАЦИЯ — разобраться или откатить"
    )
    print(
        f"Выпуск {release}: контрольных верно {passed}/{len(controls)} (порог {THRESHOLD}) — {verdict}"
    )
    sys.exit(0 if passed >= THRESHOLD else 1)


if __name__ == "__main__":
    main()
