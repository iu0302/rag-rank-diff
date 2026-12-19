"""Export three BM25 runs on BEIR SciFact with fresh in-memory FTS5 indexes."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns
from urllib.request import urlopen
from zipfile import ZipFile

URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip"
SHA256 = "536e14446a0ba56ed1398ab1055f39fe852686ecad24a6306c80c490fa8e0165"
STOP = frozenset(
    "a an and are as at be by for from in is of on or that the to was were with".split()
)
CONFIGS = (
    ("raw", "unicode61", False),
    ("filtered", "unicode61", True),
    ("porter", "porter unicode61", True),
)


def dataset(archive):
    if archive:
        data = archive.read_bytes()
    else:
        with urlopen(URL, timeout=60) as response:
            data = response.read(3_000_000)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("SciFact archive checksum mismatch")
    with ZipFile(io.BytesIO(data)) as z:
        with z.open("scifact/corpus.jsonl") as stream:
            docs = [json.loads(line) for line in stream]
        with z.open("scifact/queries.jsonl") as stream:
            queries = {q["_id"]: q["text"] for q in map(json.loads, stream)}
        labels = {}
        with z.open("scifact/qrels/test.tsv") as stream:
            for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8"), delimiter="\t"):
                if int(row["score"]) > 0:
                    labels.setdefault(row["query-id"], []).append(row["corpus-id"])
    return docs, {key: queries[key] for key in labels}, labels


def expression(query, filtered):
    tokens = dict.fromkeys(re.findall(r"[^\W_]+", query.lower()))
    terms = [t for t in tokens if not filtered or t not in STOP]
    return " OR ".join(f'"{term}"' for term in (terms or tokens))


def search(db, terms):
    return [
        row[0]
        for row in db.execute(
            "SELECT id FROM docs WHERE docs MATCH ? ORDER BY bm25(docs), id LIMIT 20", (terms,)
        )
    ]


def retrieve(docs, queries, tokenizer, filtered):
    with closing(sqlite3.connect(":memory:")) as db:
        if tokenizer not in ("unicode61", "porter unicode61"):
            raise ValueError("unknown tokenizer")
        db.execute(
            f"CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED,title,body, tokenize='{tokenizer}')"
        )
        db.executemany(
            "INSERT INTO docs VALUES(?,?,?)", ((d["_id"], d["title"], d["text"]) for d in docs)
        )
        db.execute("INSERT INTO docs(docs) VALUES('optimize')")
        for query in list(queries.values())[:10]:
            search(db, expression(query, filtered))
        for key, query in queries.items():
            terms = expression(query, filtered)
            start = perf_counter_ns()
            ids = search(db, terms)
            elapsed = (perf_counter_ns() - start) / 1_000_000
            yield {"id": key, "results": ids, "latency_ms": elapsed}


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        for row in rows:
            print(json.dumps(row), file=out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for labels and ranked IDs")
    parser.add_argument("--archive", type=Path, help="use local scifact.zip instead of downloading")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output directory already exists")
    docs, queries, labels = dataset(args.archive)
    print(
        f"Python {sys.version.split()[0]} / SQLite {sqlite3.sqlite_version} / {len(docs)} documents / {len(labels)} test queries"
    )
    args.output.mkdir()
    write(args.output / "labels.jsonl", ({"id": k, "relevant": v} for k, v in labels.items()))
    for name, tokenizer, filtered in CONFIGS:
        print(f"Running {name}", flush=True)
        write(args.output / f"{name}.jsonl", retrieve(docs, queries, tokenizer, filtered))


if __name__ == "__main__":
    main()
