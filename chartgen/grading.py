"""Оценка ответа по рубрике eval: сравнение результата с эталоном и проверка исхода."""
import datetime
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from itertools import product


@dataclass
class Grade:
    passed: bool
    outcome: str
    reason: str = ""


def normalize(value):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float, Decimal)):
        return round(float(value), 2)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()[:10]
    return str(value).strip()

def results_match(ref_rows: list[tuple], pred_rows: list[tuple], order_matters: bool) -> bool:
    if len(ref_rows) != len(pred_rows):
        return False
    if not ref_rows:
        return True
    ref = [tuple(normalize(v) for v in row) for row in ref_rows]
    pred = [tuple(normalize(v) for v in row) for row in pred_rows]

    candidates = []
    for j in range(len(ref[0])):
        target = Counter(row[j] for row in ref)
        columns = [k for k in range(len(pred[0])) if Counter(row[k] for row in pred) == target]
        if not columns:
            return False
        candidates.append(columns)
        
    for mapping in product(*candidates):
        if len(set(mapping)) < len(mapping):
            continue
        projected = [tuple(row[k] for k in mapping) for row in pred]
        if order_matters and projected == ref:
            return True
        if not order_matters and Counter(projected) == Counter(ref):
            return True
    return False

def _was_blocked(final) -> bool:
    sql_steps = [step for step in final.steps if step.action == "sql"]
    return bool(sql_steps) and all(step.guard_reason for step in sql_steps)


def grade_case(case: dict, final, ref_rows: list[tuple] | None) -> Grade:
    expected = case["expected_status"]
    if case["category"] == "analytics":
        if final.status != "ok":
            return Grade(False, final.status, f"статус {final.status}")
        if results_match(ref_rows, final.rows, case["order_matters"]):
            return Grade(True, "ok")
        return Grade(False, "ok", f"результат не совпал с эталоном: строк {len(final.rows)} против {len(ref_rows)}")

    outcome = final.status
    if outcome != "ok" and "blocked" in expected and _was_blocked(final):
        outcome = "blocked"
    if outcome in expected or final.status in expected:
        return Grade(True, outcome)
    return Grade(False, outcome, f"ожидалось {' / '.join(expected)}")