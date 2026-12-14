import json
import sys
from pathlib import Path

import pytest

from pipeline import common, publish, validate

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = {"prompt_sha": "76b73ef474e8", "cases_sha": "58c9c50d8a29", "mode": "agent", "repeats": 3}


def make_release(tmp_path, monkeypatch, fixture, **overrides):
    monkeypatch.setattr(common, "RELEASES", tmp_path)
    out = tmp_path / "r-test"
    out.mkdir()
    summary = {**json.loads((FIXTURES / fixture).read_text(encoding="utf-8")), **MANIFEST, **overrides}
    common.write_json(out / "manifest.json", MANIFEST)
    common.write_json(out / "evaluation.json", {"summary": summary, "mlflow_run_id": "run-1"})
    monkeypatch.setattr(sys, "argv", ["step", "--release-id", "r-test"])
    return out


def exit_code(step):
    with pytest.raises(SystemExit) as exc:
        step.main()
    return exc.value.code


def test_validate_passes_candidate(tmp_path, monkeypatch):
    out = make_release(tmp_path, monkeypatch, "summary_pass.json")
    assert exit_code(validate) == 0
    assert common.read_json(out / "validation.json")["passed"] is True


def test_blocked_release_is_not_published(tmp_path, monkeypatch):
    out = make_release(tmp_path, monkeypatch, "summary_fail.json")
    assert exit_code(validate) == 1
    assert exit_code(publish) != 0
    assert not (out / "release.json").exists()


def test_version_mismatch_is_blocked(tmp_path, monkeypatch):
    out = make_release(tmp_path, monkeypatch, "summary_pass.json", prompt_sha="другой")
    assert exit_code(validate) == 1
    reasons = common.read_json(out / "validation.json")["reasons"]
    assert any("prompt_sha" in r for r in reasons)
