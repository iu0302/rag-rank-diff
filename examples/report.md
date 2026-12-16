## Retrieval at 2 · 3 queries

| Metric | Baseline | Candidate | Change |
|---|---:|---:|---:|
| Recall@2 | 0.3333 | 0.8333 | +0.5000 |
| MRR@2 | 0.3333 | 1.0000 | +0.6667 |
| nDCG@2 | 0.3333 | 0.8710 | +0.5377 |

| Query | Δ Recall | Δ RR | Δ nDCG | Lost | Gained |
|---|---:|---:|---:|---|---|
| backup | -0.5000 | +0.0000 | -0.3869 | storage | — |
| reset-password | +1.0000 | +1.0000 | +1.0000 | — | accounts |
| stream | +1.0000 | +1.0000 | +1.0000 | — | sse |
