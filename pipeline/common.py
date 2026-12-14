"""Общее для шагов пайплайна: папка выпуска и надёжная запись JSON."""

import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASES = ROOT / "artifacts" / "releases"


def release_dir(release_id: str) -> Path:
    return RELEASES / release_id


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def step_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--release-id",
        required=True,
        help="идентификатор выпуска, например r20261214-1",
    )
    return parser


def display(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)
