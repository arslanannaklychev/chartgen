from ops.summary import percentile, summarize


def record(release, status, latency):
    return {
        "release": release,
        "status": status,
        "latency_s": latency,
        "attempts": 1,
        "prompt_tokens": 100,
        "completion_tokens": 20,
        "cost_rub": 0.01,
    }


def test_percentile():
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 50) == 3.0
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 95) == 5.0


def test_summary_is_grouped_by_release():
    summary = summarize(
        [record("r1", "ok", 2.0), record("r1", "error", 10.0), record("r2", "ok", 3.0)]
    )
    assert summary["r1"]["requests"] == 2
    assert summary["r1"]["error_share"] == 0.5
    assert summary["r1"]["statuses"] == {"ok": 1, "error": 1}
    assert summary["r2"]["latency_p95"] == 3.0
    assert summary["r2"]["tokens"] == 120
