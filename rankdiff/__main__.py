"""Command line interface for retrieval comparisons."""

import argparse
import json
import sys
from pathlib import Path

from .core import METRICS, compare, load
from .report import write_html


def cell(value: str) -> str:
    # Encode punctuation from external IDs so it cannot alter the Markdown table.
    return "".join(c if c.isalnum() or c in "._-" else f"&#{ord(c)};" for c in value)


def markdown(report: dict) -> str:
    k, means = report["k"], report["mean"]
    out = [
        f"## Retrieval at {k} · {len(report['queries'])} queries",
        "",
        "| Metric | Baseline | Candidate | Change |",
        "|---|---:|---:|---:|",
    ]
    for metric, label in zip(METRICS, ("Recall", "MRR", "nDCG"), strict=True):
        a, b = (means[side][metric] for side in ("baseline", "candidate"))
        out.append(f"| {label}@{k} | {a:.4f} | {b:.4f} | {b - a:+.4f} |")
    out += [
        "",
        "| Query | Δ Recall | Δ RR | Δ nDCG | Lost | Gained |",
        "|---|---:|---:|---:|---|---|",
    ]
    for row in report["queries"]:
        delta = [row["candidate"][m] - row["baseline"][m] for m in METRICS]
        fields = [cell(row["id"]), *(f"{v:+.4f}" for v in delta)]
        fields.extend(", ".join(map(cell, row[key])) or "—" for key in ("lost", "gained"))
        out.append("| " + " | ".join(fields) + " |")
    return "\n".join(out)


def main(argv=None) -> int:
    # Both the installed command and python -m must support redirected output on Windows.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "history":
        from .history import run_history

        return run_history(argv[1:])
    if argv and argv[0] in ("collect", "convert"):
        from .sources import run_source

        return run_source(argv)
    parser = argparse.ArgumentParser(
        description="Compare retrieval runs using binary labels.",
        epilog="Use 'rankdiff history --help' for trends and latency, 'collect' for Dify or RAGFlow, or 'convert' for saved responses.",
    )
    for name in ("labels", "baseline", "candidate"):
        parser.add_argument(name, type=Path, help=f"{name} JSONL file")
    parser.add_argument("-k", type=int, default=5, help="ranking cutoff (default 5)")
    parser.add_argument("--json", action="store_true", help="print unrounded JSON with hit ranks")
    parser.add_argument(
        "--html",
        type=Path,
        metavar="PATH",
        help="also write an offline interactive report to a new HTML file",
    )
    parser.add_argument(
        "--fail-on",
        choices=(*METRICS, "lost"),
        help="exit 1 if a mean falls or any previously retrieved relevant ID is lost",
    )
    args = parser.parse_args(argv)
    try:
        labels = load(args.labels, "relevant")
        baseline = load(args.baseline, "results")
        candidate = load(args.candidate, "results")
        report = compare(labels, baseline, candidate, args.k)
        if args.html:
            write_html(args.html, report, baseline, candidate)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else markdown(report))
    gate = args.fail_on
    if gate == "lost":
        return int(any(row["lost"] for row in report["queries"]))
    if gate:
        means = report["mean"]
        return int(means["candidate"][gate] < means["baseline"][gate] - 1e-12)
    return 0


if __name__ == "__main__":
    sys.exit(main())
