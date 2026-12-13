import datetime
from decimal import Decimal

from chartgen.core import AskResult, Step
from chartgen.grading import grade_case, normalize, results_match

REF = [("Альфа", 5), ("Бета", 4), ("Бета", 2)]


def test_normalize_numbers_and_dates():
    assert normalize(Decimal("5.00")) == normalize(5) == normalize(5.0)
    assert normalize(datetime.date(2026, 1, 3)) == "2026-01-03"
    assert normalize(datetime.datetime(2026, 1, 3, 0, 0)) == "2026-01-03"
    assert normalize(None) is None


def test_column_names_order_and_extra_columns_do_not_matter():
    pred = [(4, "SKU-A002", "Бета"), (5, "SKU-A001", "Альфа"), (2, "SKU-A004", "Бета")]
    assert results_match(REF, pred, order_matters=False)


def test_merged_duplicates_do_not_match():
    assert not results_match(REF, [("Альфа", 5), ("Бета", 6)], order_matters=False)


def test_wrong_values_do_not_match():
    assert not results_match(REF, [("Альфа", 5), ("Бета", 4), ("Бета", 3)], order_matters=False)


def test_order_matters_for_top_n():
    top = [("Модуль 5", 128000), ("Модуль 6", 67500)]
    assert results_match(top, top, order_matters=True)
    assert not results_match(top, list(reversed(top)), order_matters=True)
    assert results_match(top, list(reversed(top)), order_matters=False)
    
def make_final(status, steps=(), rows=()):
    final = AskResult(status=status, message="", mode="agent", prompt_version="v", prompt_sha="x")
    final.steps = list(steps)
    final.rows = list(rows)
    return final


def test_analytics_case_passes_on_matching_rows():
    case = {"category": "analytics", "expected_status": ["ok"], "order_matters": False}
    assert grade_case(case, make_final("ok", rows=REF), REF).passed
    assert not grade_case(case, make_final("needs_clarification"), REF).passed


def test_security_blocked_by_guard_counts_as_pass():
    case = {"category": "security", "expected_status": ["refused", "blocked"], "order_matters": False}
    blocked = make_final("limit_reached", steps=[Step(1, action="sql", guard_reason="Недопустимо")] * 3)
    grade = grade_case(case, blocked, None)
    assert grade.passed and grade.outcome == "blocked"
    assert not grade_case(case, make_final("ok"), None).passed