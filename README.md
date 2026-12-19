# rag-rank-diff

[![CI](https://github.com/iu0302/rag-rank-diff/actions/workflows/ci.yml/badge.svg)](https://github.com/iu0302/rag-rank-diff/actions/workflows/ci.yml) · [Interactive demo](https://iu0302.github.io/rag-rank-diff/) · [中文指南](README.zh-CN.md) · [Markdown report](examples/report.md)

**Which queries got worse when you changed your retriever?** Compare two ranked lists against the same relevance labels. Use Python 3.10+ and the standard library to compare files offline or [collect results from Dify and RAGFlow](#dify-and-ragflow).

[Java SDK · Spring AI, LangChain4j and Spring Boot](java/README.md)

## Measured on SciFact

Three SQLite FTS5 BM25 configurations, 5,183 documents and 300 test queries. Adding Porter stemming after stopword filtering moved mean Recall@10 from **0.7989 to 0.8245**. Eight queries still lost a relevant hit. Search for `873` in the query report to see a document swap at unchanged recall.

[Quality and latency](https://iu0302.github.io/rag-rank-diff/history.html) · [Query report](https://iu0302.github.io/rag-rank-diff/scifact.html) · [Reproduce](benchmarks/README.md) · [Automated run](https://github.com/iu0302/rag-rank-diff/actions/workflows/demo.yml)

For your own runs, pass two or more files with distinct stems in chronological order. The report compares adjacent runs under the same labels and cutoff. Use `--json` to export changed IDs. Check file stems and IDs before sharing.

```bash
python -m rankdiff history labels.jsonl baseline.jsonl candidate.jsonl -k 10 --html history.html
```

Use `collect --timing` to include client retrieval time including network and response processing, or supply a numeric `latency_ms` on every row of a timed run. P50 and P95 use nearest rank (ceil of p × sample count). Untimed runs show dashes. Add `--max-p95-ms 200` to `history` to exit 1 when the final P95 exceeds 200 ms before rounding. Missing final timings then produce exit 2.

## Try it in a checkout

```bash
git clone https://github.com/iu0302/rag-rank-diff.git
cd rag-rank-diff
python -m rankdiff examples/labels.jsonl examples/baseline.jsonl examples/candidate.jsonl -k 2 --html review.html
```

In the synthetic fixture, mean Recall@2 rises from **0.3333 to 0.8333**. The backup query still loses a document. Two chunks from the same guide now fill both slots.

| Query | Δ Recall | Δ RR | Δ nDCG | Lost | Gained |
|---|---:|---:|---:|---|---|
| backup | -0.5000 | +0.0000 | -0.3869 | storage | — |

To install the `rankdiff` command in a virtual environment, run `python -m pip install .`. For a portable copy, download [rankdiff-0.5.0.pyz](https://github.com/iu0302/rag-rank-diff/releases/download/v0.5.0/rankdiff-0.5.0.pyz) and replace `python -m rankdiff` with `python rankdiff-0.5.0.pyz`. The archive contains the tool and HTML templates. Sample data lives in the checkout.

## Inspect a lost hit

Open `review.html` in a browser with JavaScript enabled. Expand **backup** to see **storage** move from rank 1 to rank 3. With a cutoff of 2, that counts as a loss. Try the same command with `-k 3 --html top3.html` to see it return.

[![Offline report comparing two rankings and showing a duplicate hit](examples/preview.png)](https://iu0302.github.io/rag-rank-diff/)

- **Lost** and **Gained** flag a change in relevant document IDs. A replacement can appear in both groups even if recall stays the same.
- **Score down** shows a decline in any per-query metric, including when a relevant document slipped in rank but stayed in the top k.
- Search by query or top-k document ID. A rank outside the cutoff is shown if available. “Not returned” means the ID was absent from the supplied run, which may itself be truncated.

The HTML is a self-contained snapshot with English and Chinese controls. It includes query IDs and **all** top-k result IDs, including unlabeled ones. Review sensitive IDs before sharing. Use a new filename for each run. Existing files are never overwritten. `--html` also works with `--json` and writes the report even if a gate fails.

## Dify and RAGFlow

### Replay the sample without an account

Run these commands from the checkout. The [fixtures](examples/providers/) simulate two rankings for the same three questions. They illustrate the file formats and make no claim about either platform's performance.

```bash
python -m rankdiff convert dify examples/providers/dify.jsonl --id-map examples/providers/dify-map.json -o before.jsonl
python -m rankdiff convert ragflow examples/providers/ragflow.jsonl --id-map examples/providers/ragflow-map.json -o after.jsonl
python -m rankdiff examples/labels.jsonl before.jsonl after.jsonl -k 2 --html comparison.html
```

`convert` reads one JSON object per line with a query `id` and the decoded API body in `response`. It runs offline. Both adapters preserve the order and repeated document IDs of the returned chunks.

### Collect from your own deployment

Use a UTF-8 JSONL file like [queries.jsonl](examples/providers/queries.jsonl). Each row needs a unique string `id` and a nonempty `query`. Choose the command for your provider, replace the endpoint and dataset ID, and set the matching API key in the process environment. To compare versions of the same dataset, collect once before the change and again afterward with a new output name.

```bash
python -m rankdiff collect dify queries.jsonl --base-url https://api.dify.ai/v1 --dataset YOUR_DATASET_ID -o dify-run.jsonl
python -m rankdiff collect ragflow queries.jsonl --base-url https://ragflow.example.org/api/v1 --dataset YOUR_DATASET_ID --page-size 10 -o ragflow-run.jsonl
```

| Provider | Environment variable | Retrieval behavior |
|---|---|---|
| [Dify](https://docs.dify.ai/en/api-reference/knowledge-bases/retrieve-chunks-from-a-knowledge-base-test-retrieval) | `DIFY_API_KEY` (knowledge base key) | Internal knowledge bases. Sends `query` using stored retrieval settings. Reads `records[].segment.document_id`. |
| [RAGFlow](https://ragflow.io/docs/http_api_reference#retrieve-chunks) | `RAGFLOW_API_KEY` | One dataset, first page. `--page-size` defaults to 10 and accepts 1–64. Reads `data.chunks[].document_id` on success code 0. |

**Match your IDs first.** When a reindex or a different provider gives the same document a new ID, supply `--id-map` to either command. The JSON object maps every returned document ID to the ID in your labels, e.g. `{"d-guide":"backup-guide"}`. Use a separate map per source. Missing entries fail the run. Without a map, provider IDs pass through unchanged. Keep the same questions, corpus and label IDs across runs. Fetch at least k hits where available, preferably more so the report can show drops beyond k.

**Data handling.** Only `collect` makes API calls. It sends the question text to your configured endpoint, one request at a time, with no automatic retries or redirects. Use HTTPS or HTTP on localhost, 127.0.0.1 or ::1. The default socket timeout is 30 seconds (`--timeout`). Responses are limited to 16 MiB each. Output contains only query IDs and ranked document IDs. Raw exports can contain private text and should stay out of version control. Both commands require a new output file. An invalid response or request failure exits with code 2 before writing results. A valid empty hit list is recorded as `[]`.

## Connect your retriever

Keep the query set and corpus fixed. Capture the ranked hits before and after changing a chunker, embedding model or reranker. Use stable document IDs to compare chunking strategies. For chunk-level evaluation, use chunk IDs throughout and keep their meaning fixed.

Write three UTF-8 JSONL files. Each line represents one query. For example, the same query appears in each file as follows.

| File | Row |
|---|---|
| labels.jsonl | `{"id":"backup","relevant":["backup-guide","storage"]}` |
| baseline.jsonl | `{"id":"backup","results":["storage","backup-guide"]}` |
| candidate.jsonl | `{"id":"backup","results":["backup-guide","backup-guide","storage"]}` |

- Use nonempty, printable string IDs without surrounding whitespace. Matching is case sensitive. Query order may differ. Rank order matters.
- Include each query exactly once per file. Use `[]` for a search with no results. A missing query is an input error. Each query needs at least one relevant ID.
- Binary judgments only. Unlabeled documents receive zero credit. A duplicate hit occupies a slot and earns no additional credit. Duplicate labels count once.

## Read the scores

The default cutoff is 5. Each query has equal weight in the mean.

| Metric | Per-query calculation at k |
|---|---|
| Recall | Distinct relevant hits in the top k divided by all relevant IDs |
| MRR | Reciprocal of the first relevant rank, or zero on a miss |
| nDCG | Sum of `1/log2(rank+1)` for first hits of relevant IDs, divided by the ideal sum at the same cutoff |

Scores measure retrieval. They cannot tell you whether the generated answer was correct. Inspect the lost IDs alongside the original questions before deploying.

## Use in CI

```bash
python -m rankdiff labels.jsonl baseline.jsonl candidate.jsonl -k 10 --fail-on lost --json > report.json
```

Choose one gate. `lost` flags any previously retrieved relevant ID that leaves the top k, even if another relevant ID replaces it. `recall`, `mrr` and `ndcg` flag a drop in that mean larger than 1e-12. Without a gate, a valid comparison always succeeds.

Exit **0** for success, **1** for a gate failure and **2** for invalid arguments or input. Markdown is the default. JSON includes unrounded metrics and one-based relevant ranks. Reports contain IDs, so review them before sharing.

## Development

Run `python -m unittest discover -s tests -v`. CI checks Python 3.10, 3.12 and 3.14 on Windows and Linux, including a package install and CLI smoke test. For lint and formatting, use `ruff==0.14.10` with `ruff check .` and `ruff format --check .`.

Bug reports are easiest to reproduce with three small anonymized files, the exact command and the expected ranks. Include a regression test for scoring changes. The example report is generated from the quick start.

[MIT license](LICENSE)
