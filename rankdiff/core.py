"""Evaluation over a fixed set of queries. All ranks are one-based."""

import json
from collections.abc import Iterator
from math import fsum, log2
from pathlib import Path
from sys import float_info

Run = dict[str, list[str]]
METRICS = ("recall", "mrr", "ndcg")


def valid_id(value: object) -> bool:
    return isinstance(value, str) and value != "" and value == value.strip() and value.isprintable()


def json_rows(path: Path) -> Iterator[tuple[str, str, dict]]:
    """Read unique query IDs and keep line numbers for actionable errors."""
    seen = set()
    with path.open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            where = f"{path}:{line_no}"
            try:
                item = json.loads(line)
            except ValueError as error:
                raise ValueError(f"{where}: invalid JSON ({error})") from error
            if not isinstance(item, dict) or not valid_id(item.get("id")):
                raise ValueError(f"{where}: expected a nonempty string id")
            key = item["id"]
            if key in seen:
                raise ValueError(f"{where}: duplicate query {key!r}")
            seen.add(key)
            yield where, key, item
    if not seen:
        raise ValueError(f"{path}: empty input")


def load(path: Path, field: str, *, timings: list[float] | None = None) -> Run:
    rows: Run = {}
    for where, key, item in json_rows(path):
        docs = item.get(field)
        if not isinstance(docs, list) or not all(map(valid_id, docs)):
            raise ValueError(f"{where}: {field} must be a list of document IDs")
        if field == "relevant" and not docs:
            raise ValueError(f"{where}: no relevant documents for {key!r}")
        if timings is not None and "latency_ms" in item:
            ms = item["latency_ms"]
            if type(ms) not in (float, int) or not 0 <= ms <= float_info.max:
                raise ValueError(f"{where}: expected finite nonnegative latency_ms")
            timings.append(float(ms))
        rows[key] = docs
    return rows


def dcg(ranks: list[int]) -> float:
    return fsum(1 / log2(rank + 1) for rank in ranks)


def score(relevant: set[str], results: list[str], k: int) -> dict:
    # Duplicate chunks from one document consume slots but earn credit only once.
    hits = {}
    for rank, doc in enumerate(results[:k], 1):
        if doc in relevant:
            hits.setdefault(doc, rank)
    ranks = list(hits.values())
    ideal = list(range(1, min(len(relevant), k) + 1))
    return {
        "recall": len(hits) / len(relevant),
        "mrr": 1 / ranks[0] if ranks else 0.0,
        "ndcg": dcg(ranks) / dcg(ideal),
        "ranks": hits,
    }


def compare(labels: Run, baseline: Run, candidate: Run, k: int) -> dict:
    if k < 1 or not labels:
        raise ValueError("need positive k and at least one labeled query")
    for name, run in (("baseline", baseline), ("candidate", candidate)):
        if labels.keys() != run.keys():
            missing = sorted(labels.keys() - run.keys())
            extra = sorted(run.keys() - labels.keys())
            raise ValueError(f"{name}: missing queries {missing}, unexpected queries {extra}")

    queries = []
    for key in sorted(labels):
        wanted = set(labels[key])
        if not wanted:
            raise ValueError(f"{key}: empty relevance set")
        before = score(wanted, baseline[key], k)
        after = score(wanted, candidate[key], k)
        queries.append(
            {
                "id": key,
                "baseline": before,
                "candidate": after,
                "lost": sorted(before["ranks"].keys() - after["ranks"].keys()),
                "gained": sorted(after["ranks"].keys() - before["ranks"].keys()),
            }
        )
    means = {
        side: {m: fsum(q[side][m] for q in queries) / len(queries) for m in METRICS}
        for side in ("baseline", "candidate")
    }
    return {"k": k, "mean": means, "queries": queries}
