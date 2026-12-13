import json
from pathlib import Path

from chartgen.gate import check_summary

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_candidate_c_passes():
    assert check_summary(load("summary_pass.json")).passed


def test_baseline_a2_is_blocked():
    result = check_summary(load("summary_fail.json"))
    assert not result.passed
    assert any("execution_accuracy: 32/42" in r for r in result.reasons)
    assert any("full_success: 50/60" in r for r in result.reasons)


def test_partial_run_is_blocked():
    summary = load("summary_pass.json")
    summary["only"] = ["A01"]
    assert not check_summary(summary).passed


def test_other_eval_set_is_blocked():
    summary = load("summary_pass.json")
    summary["execution_accuracy"] = {"passed": 33, "total": 33}
    result = check_summary(summary)
    assert not result.passed
    assert any("не основной набор" in r for r in result.reasons)