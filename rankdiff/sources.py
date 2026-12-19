"""CLI for collecting live rankings and converting saved responses."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter_ns

from .core import Run, json_rows, valid_id
from .providers import PROVIDERS, Retriever, documents


def _unique(pairs):
    mapping = {}
    for source, target in pairs:
        if source in mapping:
            raise ValueError("duplicate source document in --id-map")
        mapping[source] = target
    return mapping


def load_map(path: Path) -> dict[str, str]:
    mapping = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    if (
        not isinstance(mapping, dict)
        or not mapping
        or not all(valid_id(k) and valid_id(v) for k, v in mapping.items())
    ):
        raise ValueError("--id-map expects a nonempty JSON object mapping IDs to IDs")
    return mapping


def _questions(path: Path) -> dict[str, str]:
    questions = {}
    for where, key, item in json_rows(path):
        query = item.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"{where}: expected nonempty query text")
        questions[key] = query
    return questions


def _normalize(ids: list[str], mapping: dict[str, str] | None) -> list[str]:
    if mapping is None:
        return ids
    for pos, doc in enumerate(ids, 1):
        if doc not in mapping:
            raise ValueError(f"no --id-map entry for document at rank {pos}")
    return [mapping[doc] for doc in ids]


def _run(args: argparse.Namespace, timings: dict[str, float]) -> Run:
    mapping = load_map(args.id_map) if args.id_map else None
    rows: Run = {}
    if args.command == "convert":
        for where, key, item in json_rows(args.input):
            try:
                ids = documents(args.provider, item.get("response"))
                rows[key] = _normalize(ids, mapping)
            except ValueError as exc:
                raise ValueError(f"{where}: {exc}") from exc
    else:
        # Validate the full input before sending the first question.
        queries = _questions(args.input)
        client = Retriever(
            args.provider,
            args.base_url,
            args.dataset,
            os.environ.get(args.provider.upper() + "_API_KEY", ""),
            args.page_size,
            args.timeout,
        )
        for index, (key, query) in enumerate(queries.items(), 1):
            try:
                start = perf_counter_ns()
                ids = client.fetch(query)
                if args.timing:
                    timings[key] = (perf_counter_ns() - start) / 1_000_000
                rows[key] = _normalize(ids, mapping)
            except ValueError as exc:
                raise ValueError(f"query {index} of {len(queries)}: {exc}") from exc
    return rows


def run_source(argv: list[str]) -> int:
    command = argv[0]
    live = command == "collect"
    parser = argparse.ArgumentParser(
        prog=f"rankdiff {command}",
        description=(
            "Send questions to a retrieval API using DIFY_API_KEY or RAGFLOW_API_KEY."
            if live
            else "Convert saved retrieval responses offline."
        ),
    )
    parser.add_argument("provider", choices=PROVIDERS)
    parser.add_argument(
        "input", type=Path, help="JSONL with id and " + ("query" if live else "response")
    )
    parser.add_argument("-o", "--output", required=True, type=Path, help="new results JSONL file")
    parser.add_argument(
        "--id-map", type=Path, help="JSON object from provider IDs to shared document IDs"
    )
    if live:
        parser.add_argument(
            "--timing", action="store_true", help="record client retrieval latency_ms per query"
        )
        parser.add_argument(
            "--base-url", required=True, help="API root ending in /v1 (Dify) or /api/v1 (RAGFlow)"
        )
        parser.add_argument("--dataset", required=True, help="one knowledge base or dataset ID")
        parser.add_argument(
            "--timeout", type=float, default=30, help="socket timeout in seconds (default 30)"
        )
        parser.add_argument(
            "--page-size", type=int, help="RAGFlow first page size, 1–64 (default 10)"
        )
    args = parser.parse_args(argv[1:])
    args.command = command
    try:
        if args.output.exists():
            raise ValueError(f"output already exists: {args.output}")
        if not args.output.parent.is_dir():
            raise ValueError("output directory does not exist")
        timings = {}
        rows = _run(args, timings)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            for key, ids in rows.items():
                row = {"id": key, "results": ids}
                if key in timings:
                    row["latency_ms"] = timings[key]
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0
