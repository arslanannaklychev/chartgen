"""Сводка эксплуатации по журналу запросов API: объём, статусы, задержка и расход по выпускам."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

DEFAULT_LOG = Path(__file__).resolve().parent.parent / "artifacts" / "logs" / "requests.jsonl"
MAX_ERROR_SHARE = 0.10
MAX_P95_LATENCY_S = 15.0


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    index = round(p / 100 * (len(ordered) - 1))
    return ordered[index]


def summarize(records: list[dict]) -> dict:
    groups = defaultdict(list)
    for record in records:
        groups[record["release"]].append(record)
    result = {}
    for release, rows in groups.items():
        latency = [r["latency_s"] for r in rows]
        statuses = Counter(r["status"] for r in rows)
        result[release] = {
            "requests": len(rows),
            "statuses": dict(statuses),
            "error_share": round(statuses.get("error", 0) / len(rows), 3),
            "latency_p50": percentile(latency, 50),
            "latency_p95": percentile(latency, 95),
            "attempts_mean": round(sum(r["attempts"] for r in rows) / len(rows), 2),
            "tokens": sum(r["prompt_tokens"] + r["completion_tokens"] for r in rows),
            "cost_rub": round(sum(r["cost_rub"] or 0 for r in rows), 4),
        }
    return result


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_LOG
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
               if line.strip()]
    print(f"Журнал: {path}, запросов: {len(records)}")
    for release, s in summarize(records).items():
        print(f"\nВыпуск {release}: запросов {s['requests']}, статусы {s['statuses']}")
        print(f"  задержка p50 {s['latency_p50']} с, p95 {s['latency_p95']} с; "
              f"попыток в среднем {s['attempts_mean']}")
        print(f"  токены {s['tokens']}, стоимость {s['cost_rub']} ₽")
        if s["error_share"] > MAX_ERROR_SHARE or s["latency_p95"] > MAX_P95_LATENCY_S:
            print(f"  ВНИМАНИЕ: доля ошибок {s['error_share']:.0%} (порог {MAX_ERROR_SHARE:.0%}) "
                  f"или p95 {s['latency_p95']} с (порог {MAX_P95_LATENCY_S} с) — разобраться или откатить")


if __name__ == "__main__":
    main()
