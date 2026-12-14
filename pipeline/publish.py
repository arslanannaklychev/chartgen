"""Шаг publish: только после validate — версия промпта в реестр MLflow и release.json."""

import sys
from datetime import datetime, timezone

import mlflow

from chartgen.prompts import load_prompt
from pipeline.common import display, read_json, release_dir, step_parser, write_json

PROMPT_NAME = "chartgen-prompt"
ALIAS = "production"


def main() -> None:
    args = step_parser("publish: опубликовать допущенный выпуск").parse_args()
    out = release_dir(args.release_id)
    validation_path = out / "validation.json"
    if not validation_path.exists() or not read_json(validation_path)["passed"]:
        sys.exit(
            f"publish: {args.release_id} не прошёл validate — публикация запрещена"
        )
    path = out / "release.json"
    if path.exists():
        print(f"publish: {args.release_id} уже опубликован — пропускаю")
        return

    manifest = read_json(out / "manifest.json")
    evaluation = read_json(out / "evaluation.json")
    bundle = load_prompt(manifest["system"], manifest["context"])
    if bundle.sha256 != manifest["prompt_sha"]:
        sys.exit("publish: файлы промпта изменились после prepare — нужен новый выпуск")

    prompt = mlflow.genai.register_prompt(
        name=PROMPT_NAME,
        template=bundle.text,
        commit_message=f"Выпуск {args.release_id}",
        tags={
            "release_id": args.release_id,
            "prompt_version": bundle.version,
            "prompt_sha": bundle.sha256,
            "eval_run_id": evaluation["mlflow_run_id"],
        },
    )
    mlflow.genai.set_prompt_alias(PROMPT_NAME, alias=ALIAS, version=prompt.version)
    mlflow.MlflowClient().set_tag(
        evaluation["mlflow_run_id"],
        "registered_prompt",
        f"{PROMPT_NAME}/{prompt.version}",
    )

    summary = evaluation["summary"]
    release = {
        "release_id": args.release_id,
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": manifest["environment"]["git_commit"],
        "image_tag": manifest["environment"]["git_commit"][:7],
        "mode": manifest["mode"],
        "system": manifest["system"],
        "context": manifest["context"],
        "prompt_version": bundle.version,
        "prompt_sha": bundle.sha256,
        "prompt_registry": {
            "name": PROMPT_NAME,
            "version": prompt.version,
            "alias": ALIAS,
        },
        "mlflow_run_id": evaluation["mlflow_run_id"],
        "llm_model": manifest["llm_model"],
        "execution_accuracy": summary["execution_accuracy"],
        "full_success": summary["full_success"],
        "security": summary["security"],
    }
    write_json(path, release)
    print(
        f"publish: {args.release_id} опубликован — {PROMPT_NAME} v{prompt.version} (@{ALIAS}), "
        f"образ chartgen-api:{release['image_tag']}"
    )
    print(f"publish: {display(path)} записан")


if __name__ == "__main__":
    main()
