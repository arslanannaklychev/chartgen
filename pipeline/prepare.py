"""Шаг prepare: фиксирует версии всех входов выпуска в manifest.json."""

import sys
from datetime import datetime, timezone

from chartgen.config import DATASET_VERSION, load_llm_settings
from chartgen.eval_run import load_cases
from chartgen.prompts import load_prompt
from chartgen.tracking import environment_tags
from pipeline.common import (
    ROOT,
    display,
    read_json,
    release_dir,
    step_parser,
    write_json,
)


def build_manifest(args) -> dict:
    bundle = load_prompt(args.system, args.context)
    _, cases_sha = load_cases(ROOT / args.cases)
    llm = load_llm_settings()
    return {
        "release_id": args.release_id,
        "mode": args.mode,
        "system": args.system,
        "context": args.context,
        "prompt_version": bundle.version,
        "prompt_sha": bundle.sha256,
        "cases_file": args.cases,
        "cases_sha": cases_sha,
        "repeats": args.repeats,
        "dataset_version": DATASET_VERSION,
        "llm_model": llm.model,
        "llm_base_url": llm.base_url,
        "llm_max_tokens": llm.max_tokens,
        "llm_reasoning_effort": llm.reasoning_effort,
        "environment": environment_tags(ROOT),
    }


def main() -> None:
    parser = step_parser("prepare: зафиксировать версии входов выпуска")
    parser.add_argument("--mode", choices=["baseline", "agent"], default="agent")
    parser.add_argument("--system", default="v1")
    parser.add_argument("--context", default="v2")
    parser.add_argument("--cases", default="eval/cases_v1.jsonl")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()

    out = release_dir(args.release_id)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "manifest.json"
    manifest = build_manifest(args)
    if path.exists():
        old = {k: v for k, v in read_json(path).items() if k != "prepared_at"}
        if old == manifest:
            print(
                f"prepare: {args.release_id} уже подготовлен с теми же версиями — пропускаю"
            )
            return
        sys.exit(
            f"prepare: {path} уже есть и отличается — для новых входов нужен новый release-id"
        )
    manifest["prepared_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(path, manifest)
    print(
        f"prepare: {display(path)} записан, промпт {manifest['prompt_version']} "
        f"({manifest['prompt_sha']}), коммит {manifest['environment']['git_commit'][:7]}"
    )


if __name__ == "__main__":
    main()
