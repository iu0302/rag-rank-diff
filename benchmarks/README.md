# SciFact · BM25 regression study

[History](https://iu0302.github.io/rag-rank-diff/history.html) · [Query review](https://iu0302.github.io/rag-rank-diff/scifact.html) · [Workflow](../.github/workflows/demo.yml)

## 复现实验 / Reproduce

在仓库根目录运行。需要支持 SQLite FTS5 的 Python 3.10+。首条命令下载 [BEIR](https://github.com/beir-cellar/beir) 提供的 [SciFact](https://github.com/allenai/scifact) 压缩包并校验 SHA-256。离线时在首条命令后添加 `--archive scifact.zip`，使用[相同的压缩包](https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip)。请使用新的输出目录和文件名。

From the repository root, use Python 3.10+ with SQLite FTS5. The first command downloads the checksum-pinned BEIR archive. Append `--archive scifact.zip` to use a local copy. Choose fresh output paths for each run.

```bash
python benchmarks/scifact.py runs
python -m rankdiff history runs/labels.jsonl runs/raw.jsonl runs/filtered.jsonl runs/porter.jsonl -k 10 --html history.html
python -m rankdiff runs/labels.jsonl runs/filtered.jsonl runs/porter.jsonl -k 10 --html scifact.html
```

## 实验设计 / Protocol

- 使用 5,183 篇文档的标题和摘要、300 条测试查询及测试集正相关标注。每组重新构建内存索引，取 BM25 排名前 20 的文档，分数相同时按字符串 ID 排序。查询按词去重后用 OR 连接。每条查询权重相同。
- Each run builds a fresh in-memory SQLite index over titles and abstracts. Retrieve 20 IDs using BM25 with lexical ID tie-breaking and unique query terms joined by OR. Use positive test judgments and macro averages at K = 10.
- `raw` uses unicode61. `filtered` removes a fixed list of English stopwords from the query. `porter` keeps that filter and applies Porter stemming to both indexing and matching. See [the exact configuration](scifact.py).
- 每组先预热 10 条查询，再串行执行全部 300 条各一次。计时范围是 SQL 执行和读取结果，不含建索引和准备查询。P95 随硬件、缓存和系统负载变化，不适合直接推算线上性能。
- After ten warm-up searches, measure one sequential pass of 300 queries. Timings include SQL execution and fetching IDs. Index construction and query preparation are excluded. Compare timings within a run on the same machine. This is a lexical retrieval experiment. It does not measure generation quality or hosted services.

## 结果 / Reference results

Python 3.10.3 · SQLite 3.37.2 · Windows

| Run | Recall@10 | MRR@10 | nDCG@10 | Lost queries | Gained queries |
|---|---:|---:|---:|---:|---:|
| raw | 0.7989 | 0.6354 | 0.6695 | — | — |
| filtered | 0.7989 | 0.6354 | 0.6695 | 0 | 0 |
| porter | 0.8245 | 0.6515 | 0.6876 | 8 | 14 |

打开 `scifact.html` 搜索 `873`。文档 `3315558` 由第 9 名降至第 11 名，`29025270` 进入第 7 名。标注的 5 篇相关文档中，两次都命中 1 篇。这条查询同时出现在丢失和新增列表里，合计 21 条查询的命中集合发生变化。加 `--fail-on lost` 可复现返回码 1，使用 `--fail-on recall` 则通过。

Query `873` swaps a relevant document at rank 9 for another at rank 7. The old hit moves to rank 11. Recall stays at 1/5. This query appears in both groups, so 21 distinct queries change hits. The last command with `--fail-on lost` exits 1 while `--fail-on recall` passes.

[GitHub Actions](https://github.com/iu0302/rag-rank-diff/actions/workflows/demo.yml) writes a summary, retains ranked IDs and reports for 14 days and publishes the HTML and [history JSON](https://iu0302.github.io/rag-rank-diff/history.json) on successful runs. Use only public data with this publishing workflow.
