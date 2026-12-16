# rag-rank-diff

[![CI](https://github.com/iu0302/rag-rank-diff/actions/workflows/ci.yml/badge.svg)](https://github.com/iu0302/rag-rank-diff/actions/workflows/ci.yml) · [Interactive demo](https://iu0302.github.io/rag-rank-diff/) · [中文指南](README.zh-CN.md) · [Markdown report](examples/report.md)

**Which queries got worse when you changed your retriever?** Compare two ranked lists against the same relevance labels. Run offline with Python 3.10+ and the standard library. No API keys, model calls or document text required.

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

To install the `rankdiff` command in a virtual environment, run `python -m pip install .`. To run directly from the checkout, use `python -m rankdiff`.

## Inspect a lost hit

Open `review.html` in a browser with JavaScript enabled. Expand **backup** to see **storage** move from rank 1 to rank 3. With a cutoff of 2, that counts as a loss. Try the same command with `-k 3 --html top3.html` to see it return.

[![Offline report comparing two rankings and showing a duplicate hit](examples/preview.png)](https://iu0302.github.io/rag-rank-diff/)

- **Lost** and **Gained** flag a change in relevant document IDs. A replacement can appear in both groups even if recall stays the same.
- **Score down** shows a decline in any per-query metric, including when a relevant document slipped in rank but stayed in the top k.
- Search by query or top-k document ID. A rank outside the cutoff is shown if available. “Not returned” means the ID was absent from the supplied run, which may itself be truncated.

The HTML is a self-contained snapshot with English and Chinese controls. It includes query IDs and **all** top-k result IDs, including unlabeled ones. Review sensitive IDs before sharing. Use a new filename for each run. Existing files are never overwritten. `--html` also works with `--json` and writes the report even if a gate fails.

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
