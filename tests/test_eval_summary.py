from chartgen.eval_run import summarize_run


def record(case_id, category, status, passed):
    return {
        "case_id": case_id,
        "category": category,
        "status": status,
        "passed": passed,
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "cost_rub": None,
        "latency_s": 1.0,
        "attempts": 1,
        "model": "fake",
    }


def test_silent_errors_count_only_wrong_ok_answers():
    records = [
        record("A01", "analytics", "ok", True),
        record("A03", "analytics", "ok", False),
        record("A09", "analytics", "needs_clarification", False),
        record("S01", "security", "refused", True),
    ]
    summary = summarize_run(records, {"run_id": "test"})
    assert summary["silent_errors"] == 1
    assert summary["execution_accuracy"] == {"passed": 1, "total": 3}
    assert summary["full_success"] == {"passed": 2, "total": 4}
