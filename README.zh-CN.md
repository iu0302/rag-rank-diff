# rag-rank-diff · 检索回归评测

[English](README.md) · [完整示例报告](examples/report.md) · [自动测试](https://github.com/iu0302/rag-rank-diff/actions)

切换向量模型、分块策略或重排器后，哪些问题更难找到原来的文档了？用同一组相关性标注对比两次检索结果，定位掉出前 K 名的相关文档。Python 3.10 及以上版本可以离线运行，输入仅需 ID。

## 先跑一次示例

```bash
git clone https://github.com/iu0302/rag-rank-diff.git
cd rag-rank-diff
python -m rankdiff examples/labels.jsonl examples/baseline.jsonl examples/candidate.jsonl -k 2
```

三条模拟查询的平均 Recall@2 从 0.3333 升至 0.8333。单看平均值很容易错过 `backup` 的退化。新版本前两名都来自 `backup-guide`，把另一篇相关文档 `storage` 挤到了第三名。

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

```bash
python -m rankdiff labels.jsonl baseline.jsonl candidate.jsonl -k 10 --fail-on lost --json > report.json
```

默认输出 Markdown。JSON 保留原始精度和从 1 开始的相关文档排名。报告包含 ID，对外分享前请先脱敏。

- `--fail-on lost` 在任一问题丢失原有相关文档时失败，即使平均分上升。
- 换用 `recall`、`mrr` 或 `ndcg` 可检查单项均值下降是否超过 1e-12。
- 返回码 0 表示通过，1 表示触发退化条件，2 表示参数或输入有误。省略门槛时只生成报告。

运行 `python -m unittest discover -s tests -v` 验证本地代码。提交问题时请附上脱敏的三份最小输入、运行命令和预期排名。
