"""Шаг evaluate: прогон eval по манифесту выпуска, запись run в MLflow."""

from chartgen.eval_run import print_summary, run_eval
from pipeline.common import (
    ROOT,
    display,
    read_json,
    release_dir,
    step_parser,
    write_json,
)


def main() -> None:
    args = step_parser("evaluate: прогнать eval для выпуска").parse_args()
    out = release_dir(args.release_id)
    manifest = read_json(out / "manifest.json")
    path = out / "evaluation.json"
    if path.exists():
        print(
            f"evaluate: {args.release_id} уже оценён (run {read_json(path)['mlflow_run_id']}) — пропускаю"
        )
        return

    outcome = run_eval(
        manifest["mode"],
        manifest["system"],
        manifest["context"],
        manifest["cases_file"],
        manifest["repeats"],
        extra_tags={"release_id": args.release_id},
    )
    print_summary(outcome.summary)
    write_json(
        path,
        {
            "release_id": args.release_id,
            "mlflow_run_id": outcome.mlflow_run_id,
            "eval_dir": str(outcome.out_dir.relative_to(ROOT)),
            "summary": outcome.summary,
        },
    )
    print(f"evaluate: {display(path)} записан")


if __name__ == "__main__":
    main()
