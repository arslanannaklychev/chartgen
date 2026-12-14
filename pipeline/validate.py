"""Шаг validate: сверка версий и quality gate. При блокировке — код выхода 1."""

import sys

from chartgen.gate import check_summary
from pipeline.common import display, read_json, release_dir, step_parser, write_json


def main() -> None:
    args = step_parser("validate: проверить выпуск по порогам").parse_args()
    out = release_dir(args.release_id)
    manifest = read_json(out / "manifest.json")
    summary = read_json(out / "evaluation.json")["summary"]

    reasons = []
    for key in ("prompt_sha", "cases_sha", "mode", "repeats"):
        if summary[key] != manifest[key]:
            reasons.append(
                f"{key}: в оценке {summary[key]}, в манифесте {manifest[key]}"
            )
    gate = check_summary(summary)
    reasons += gate.reasons
    passed = not reasons

    write_json(
        out / "validation.json",
        {"release_id": args.release_id, "passed": passed, "reasons": reasons},
    )
    print(f"validate: {args.release_id} — {'ДОПУЩЕН' if passed else 'ЗАБЛОКИРОВАН'}")
    for reason in reasons:
        print(f"  - {reason}")
    print(f"validate: {display(out / 'validation.json')} записан")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
