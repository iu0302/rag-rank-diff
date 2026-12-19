"""Portable, offline review of retrieval changes."""

import json
from importlib.resources import files
from pathlib import Path

from .core import Run


def _ranking(results: list[str], k: int, missing: list[str]) -> dict:
    # Record where a lost or gained hit first appeared outside the other top k.
    # Do not copy unrelated IDs from the tail into the report.
    remaining = set(missing)
    later = {}
    for index in range(k, len(results)):
        if not remaining:
            break
        doc = results[index]
        if doc in remaining:
            later[doc] = index + 1
            remaining.remove(doc)
    return {"top": results[:k], "later": later}


def write_html(path: Path, report: dict, baseline: Run, candidate: Run) -> None:
    """Write a new report without changing the CLI's public JSON format."""
    rows = []
    for row in report["queries"]:
        key = row["id"]
        rows.append(
            {
                **row,
                "before": _ranking(baseline[key], report["k"], row["gained"]),
                "after": _ranking(candidate[key], report["k"], row["lost"]),
            }
        )
    render(path, "report.html", {**report, "queries": rows})


def render(path: Path, resource: str, data: dict) -> None:
    if path.suffix.lower() not in {".htm", ".html"}:
        raise ValueError("use an .html or .htm filename for --html")
    # A script data block is parsed as raw text even with type=application/json.
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
    template = files("rankdiff").joinpath(resource).read_text(encoding="utf-8")
    page = template.replace("<!-- DATA -->", payload.replace("<", r"\u003c"))
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(page)
