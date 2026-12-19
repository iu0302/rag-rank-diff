"""Evaluate ordered snapshots against one set of relevance labels."""

import argparse
import json
from math import isfinite
from pathlib import Path

from .core import METRICS, compare, load, valid_id
from .report import render


def percentiles(samples: list[float]) -> dict:
    if not samples:
        return {}
    ordered = sorted(samples)
    # Nearest rank, one-based. Integer arithmetic avoids rounding at exact boundaries.
    return {f"p{p}": ordered[(p * len(ordered) - 1) // 100] for p in (50, 95)}


def history(labels: Path, paths: list[Path], k: int) -> dict:
    if len(paths) < 2:
        raise ValueError("provide at least two runs in chronological order")
    truth = load(labels, "relevant")
    previous = None
    snapshots = []
    names = set()
    for path in paths:
        name = path.stem
        if not valid_id(name) or name in names:
            raise ValueError(f"each run needs a distinct printable file stem: {path}")
        names.add(name)
        samples = []
        current = load(path, "results", timings=samples)
        if samples and len(samples) != len(current):
            raise ValueError(f"{path}: include latency_ms for every query or none")
        report = compare(truth, previous if previous is not None else current, current, k)
        changes = [
            {key: q[key] for key in ("id", "lost", "gained")}
            for q in report["queries"]
            if q["lost"] or q["gained"]
        ]
        snapshots.append(
            {
                "name": name,
                **report["mean"]["candidate"],
                "latency_ms": percentiles(samples),
                "lost": sum(bool(q["lost"]) for q in changes),
                "gained": sum(bool(q["gained"]) for q in changes),
                "changes": changes,
            }
        )
        previous = current
    return {"k": k, "queries": len(truth), "runs": snapshots}


def markdown(data: dict) -> str:
    k = data["k"]
    lines = [
        f"## Retrieval history · {data['queries']} queries",
        "",
        f"| Run | Recall@{k} | MRR@{k} | nDCG@{k} | P50 ms | P95 ms | Lost | Gained |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for i, row in enumerate(data["runs"]):
        name = "".join(c if c.isalnum() or c in "._-" else f"&#{ord(c)};" for c in row["name"])
        times = row["latency_ms"]
        fields = [name, *(f"{row[key]:.4f}" for key in METRICS)]
        fields.extend(f"{times[p]:.3f}" if times else "—" for p in ("p50", "p95"))
        fields.extend(str(row[key]) if i else "—" for key in ("lost", "gained"))
        lines.append("| " + " | ".join(fields) + " |")
    lines.extend(
        ["", "Lost and gained count queries with changed relevant hits vs. the preceding run."]
    )
    if "budget" in data:
        budget = data["budget"]
        status = "Exceeded" if budget["exceeded"] else "Passed"
        lines.append(f"\nLatest P95 budget {budget['max_p95_ms']} ms · {status}")
    return "\n".join(lines)


def run_history(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="rankdiff history", description=__doc__)
    parser.add_argument("labels", type=Path)
    parser.add_argument("runs", type=Path, nargs="+", help="ordered JSONL files with unique stems")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument(
        "--max-p95-ms", type=float, help="exit 1 if the last run exceeds this P95 budget"
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--html", type=Path, help="new offline history report")
    args = parser.parse_args(argv)
    try:
        data = history(args.labels, args.runs, args.k)
        budget = args.max_p95_ms
        failed = False
        if budget is not None:
            if not isfinite(budget) or budget < 0:
                raise ValueError("expected a finite nonnegative P95 budget")
            times = data["runs"][-1]["latency_ms"]
            if not times:
                raise ValueError("the last run needs latency_ms to check the P95 budget")
            failed = times["p95"] > budget
            data["budget"] = {"max_p95_ms": budget, "exceeded": failed}
        if args.html:
            render(args.html, "history.html", data)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else markdown(data))
    return int(failed)
