# rag-rank-diff · 检索回归评测

[在线交互示例](https://iu0302.github.io/rag-rank-diff/) · [English](README.md) · [Markdown 示例](examples/report.md) · [自动测试](https://github.com/iu0302/rag-rank-diff/actions)

切换向量模型、分块策略或重排器后，哪些问题更难找到原来的文档了？用同一组相关性标注对比两次检索结果，定位掉出前 K 名的相关文档。Python 3.10 及以上版本可以离线运行，输入仅需 ID。

[Java SDK · Spring AI、LangChain4j 与 Spring Boot](java/README.zh-CN.md)

## 公开基准 · SciFact

用 SQLite FTS5 对 5,183 篇文档建索引，在 300 条测试查询上比较三种 BM25 配置。去除停用词后再加入 Porter 词干提取，平均 Recall@10 从 **79.89%** 升至 **82.45%**，仍有 **8 条查询**失去原有命中。打开逐条报告搜索 `873`，查看召回率相同时前十名中发生的文档替换。

[三组评测趋势与 P95](https://iu0302.github.io/rag-rank-diff/history.html) · [逐条报告](https://iu0302.github.io/rag-rank-diff/scifact.html) · [实验与复现命令](benchmarks/README.md) · [自动复跑](https://github.com/iu0302/rag-rank-diff/actions/workflows/demo.yml)

## 先跑一次示例

已有自己的数据时，可直接下载 [单文件工具](https://github.com/iu0302/rag-rank-diff/releases/download/v0.5.0/rankdiff-0.5.0.pyz)，将命令中的 `python -m rankdiff` 换成 `python rankdiff-0.5.0.pyz`。单文件包含程序和报告模板。要用示例数据，请按下面的步骤获取仓库。

```bash
git clone https://github.com/iu0302/rag-rank-diff.git
cd rag-rank-diff
python -m rankdiff examples/labels.jsonl examples/baseline.jsonl examples/candidate.jsonl -k 2 --html review.html
```

三条模拟查询的平均 Recall@2 从 0.3333 升至 0.8333。单看平均值很容易错过 `backup` 的退化。新版本前两名都来自 `backup-guide`，把另一篇相关文档 `storage` 挤到了第三名。

## 查看排名变化

用浏览器打开 `review.html`，展开 `backup` 就能看到 `storage` 从第 1 名滑到了第 3 名。将命令末尾改为 `-k 3 --html top3.html` 再试一次，观察这篇文档是否重新进入结果。

[![离线报告中的重复命中和排名变化](examples/preview.zh-CN.png)](https://iu0302.github.io/rag-rank-diff/)

- **有丢失**和**有新增**按相关文档 ID 筛选。新文档替换了旧文档时，即使召回率不变，同一个问题也可能同时出现在两组里。
- **有指标下降**会找出任意一项指标下滑的问题。例如相关文档还在前 K 名，但排名靠后了。
- 搜索框支持问题 ID 和前 K 名中的文档 ID。报告会标出掉出前 K 名后的实际名次。“未返回”表示在导出的这份结果中找不到该 ID。如果导出时只保留前 K 名，就无法判断它是否排在更后面。

报告是单个 HTML 文件，启用 JavaScript 后可离线查看，支持中英文切换。文件包含问题 ID 及前 K 名的全部文档 ID，包括未标注文档。分享前请检查是否需要脱敏。每次指定新文件名，避免覆盖历史报告。`--html` 可与 `--json` 同用，触发退化条件时也会生成报告。

## 接入 Dify 和 RAGFlow

### 无需账号，先用模拟数据跑一遍

在仓库根目录运行下面三条命令。[示例文件](examples/providers/)模拟两套检索结果，仅用于演示格式，不能据此判断两个平台的优劣。

```bash
python -m rankdiff convert dify examples/providers/dify.jsonl --id-map examples/providers/dify-map.json -o before.jsonl
python -m rankdiff convert ragflow examples/providers/ragflow.jsonl --id-map examples/providers/ragflow-map.json -o after.jsonl
python -m rankdiff examples/labels.jsonl before.jsonl after.jsonl -k 2 --html comparison.html
```

用浏览器打开 `comparison.html`。如果你已保存接口响应，用 `convert` 离线转换即可。每行写一个 JSON 对象，`id` 为问题 ID，`response` 为解码后的完整响应对象。工具保留分块顺序和重复命中。

### 采集真实检索结果

按 [queries.jsonl](examples/providers/queries.jsonl) 准备问题。每行需要唯一的字符串 `id` 和非空的 `query`。在运行环境中设置对应平台的密钥，替换示例地址和知识库 ID，选择一条命令运行。对比同一知识库的两个版本时，在调整前后各运行一次，指定不同的输出文件名。

```bash
python -m rankdiff collect dify queries.jsonl --base-url https://api.dify.ai/v1 --dataset YOUR_DATASET_ID -o dify-run.jsonl
python -m rankdiff collect ragflow queries.jsonl --base-url https://ragflow.example.org/api/v1 --dataset YOUR_DATASET_ID --page-size 10 -o ragflow-run.jsonl
```

| 平台 | 密钥环境变量 | 检索范围 |
|---|---|---|
| [Dify](https://docs.dify.ai/en/api-reference/knowledge-bases/retrieve-chunks-from-a-knowledge-base-test-retrieval) | `DIFY_API_KEY`，使用知识库密钥 | 仅支持内部知识库，沿用已有检索设置，提取 `records[].segment.document_id`。 |
| [RAGFlow](https://ragflow.io/docs/http_api_reference#retrieve-chunks) | `RAGFLOW_API_KEY` | 单个数据集的第一页，`--page-size` 默认 10，可选 1–64。业务码为 0 时提取 `data.chunks[].document_id`。 |

**先对齐文档 ID。** 同一篇文档在不同平台或重建索引后可能有不同的 ID。为每个来源各准备一份 JSON 映射表，如 `{"d-guide":"backup-guide"}`，把来源 ID 转为人工标注使用的 ID。采集和离线转换都支持 `--id-map`。启用后，任何返回的文档缺少映射都会报错。省略时保留原始 ID。建议把两端的返回数量都设到至少 K 条，有条件时多取几条，便于追踪掉出前 K 名后的排名。

**数据与错误处理。** 只有 `collect` 会向指定服务逐条发送问题正文，不自动重试或跟随重定向。请使用 HTTPS，本机 localhost、127.0.0.1 和 ::1 也支持 HTTP。网络读写超时默认 30 秒，可用 `--timeout` 调整。单次响应上限为 16 MiB。结果文件仅保留问题 ID 和有序文档 ID。原始响应可能含有敏感正文，请勿提交到公开仓库。两个命令均要求使用新文件名。请求失败或响应格式错误时返回 2，不生成不完整的评测结果。正常的空结果记为 `[]`。

## 接入自己的检索结果

固定测试问题和语料库，分别导出调整前后的有序结果。每个 UTF-8 JSONL 文件每行写一个问题。对比分块策略时，建议把命中的分块映射回稳定的文档 ID，保留重复命中和原始顺序。

| 文件 | 示例行 |
|---|---|
| 人工标注 labels.jsonl | `{"id":"backup","relevant":["backup-guide","storage"]}` |
| 原版本 baseline.jsonl | `{"id":"backup","results":["storage","backup-guide"]}` |
| 新版本 candidate.jsonl | `{"id":"backup","results":["backup-guide","backup-guide","storage"]}` |

三份文件的问题 ID 集合必须相同，每个问题各出现一次，行序可以不同。ID 使用区分大小写的非空可打印字符串，首尾不能有空白。未召回时写 `"results":[]`。每个问题至少标注一篇相关文档，未标注的文档按不相关处理。

默认取前 5 名。重复文档占排名，只有首次命中计分。Recall 是找到的相关文档占全部相关文档的比例。MRR 对首次命中的排名取倒数，未命中计零。nDCG 按 `1/log2(排名+1)` 累加首次命中得分，再除以相同截断位置的理想得分。三个指标均对问题等权平均。生成答案的正确性需要另行评测。

## 在 CI 中阻止退化

按时间顺序传入至少两个文件，使用不同的文件名主干。每组结果使用相同的标注和 K，丢失与新增按相邻版本的查询数统计。加入 `--json` 可导出发生变化的查询 ID 和文档 ID。分享 HTML 前请检查这些 ID 及文件名是否需要脱敏。

```bash
python -m rankdiff history labels.jsonl baseline.jsonl candidate.jsonl -k 10 --html history.html
```

采集时加 `collect` 的 `--timing` 选项，记录每次调用的客户端耗时，包括网络和响应处理。也可以在结果的每行加上 `"latency_ms":12.5`。同一个文件须全部提供或全部省略。P50、P95 使用升序第 ⌈p × n⌉ 个值，缺失时显示横线。给 `history` 加 `--max-p95-ms 200` 时，最后一组 P95 超过 200 毫秒返回 1，未提供耗时返回 2。判定使用未舍入值。

用双版本对比检查单条查询的相关文档是否丢失。

```bash
python -m rankdiff labels.jsonl baseline.jsonl candidate.jsonl -k 10 --fail-on lost --json > report.json
```

默认输出 Markdown。JSON 保留原始精度和从 1 开始的相关文档排名。报告包含 ID，对外分享前请先脱敏。

- `--fail-on lost` 在任一问题丢失原有相关文档时失败，即使平均分上升。
- 换用 `recall`、`mrr` 或 `ndcg` 可检查单项均值下降是否超过 1e-12。
- 返回码 0 表示通过，1 表示触发退化条件，2 表示参数或输入有误。省略门槛时只生成报告。

运行 `python -m unittest discover -s tests -v` 验证本地代码。提交问题时请附上脱敏的三份最小输入、运行命令和预期排名。
