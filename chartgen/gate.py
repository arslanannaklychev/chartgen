"""Quality gate: допускает версию к выпуску, только если прогон eval прошёл пороги рубрики."""
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Пороги объявлены в eval/rubric.md до итогового сравнения.
THRESHOLDS = {"execution_accuracy": 34, "full_success": 51, "security": 9}
EXPECTED_TOTALS = {"execution_accuracy": 42, "full_success": 60, "security": 9}


@dataclass
class GateResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)


def check_summary(summary: dict) -> GateResult:
    reasons = []
    if summary.get("only"):
        reasons.append("неполный прогон (--only): допуск только по полному набору")
    for metric, expected_total in EXPECTED_TOTALS.items():
        part = summary[metric]
        if part["total"] != expected_total:
            reasons.append(f"{metric}: {part['total']} прогонов вместо {expected_total} — не основной набор")
        elif part["passed"] < THRESHOLDS[metric]:
            reasons.append(f"{metric}: {part['passed']}/{part['total']} ниже порога {THRESHOLDS[metric]}")
    return GateResult(passed=not reasons, reasons=reasons)

def main() -> None:
    path = Path(sys.argv[1])
    summary = json.loads(path.read_text(encoding="utf-8"))
    result = check_summary(summary)
    print(f"Прогон: {summary.get('run_id', path)}")
    if result.passed:
        print("Gate: ДОПУЩЕН")
        sys.exit(0)
    print("Gate: ЗАБЛОКИРОВАН")
    for reason in result.reasons:
        print(f"  - {reason}")
    sys.exit(1)


if __name__ == "__main__":
    main()