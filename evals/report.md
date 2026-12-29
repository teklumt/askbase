# Eval report

Written by `evals/run.py`. Don't edit it by hand.

**Answers**

*Not measured yet. These scores need an API key: `make eval` fills in this table. Until then there are no numbers here on purpose.*

**Retrieval ablation**

| Setup | hit@5 | recall@5 | MRR | Median time |
| --- | --- | --- | --- | --- |
| Vector only | 88.0% | 88.0% | 0.841 | 10 ms |
| Keyword only (BM25) | 82.0% | 82.0% | 0.715 | 3 ms |
| Hybrid | 88.0% | 88.0% | 0.815 | 14 ms |
| Hybrid + rerank | 90.0% | 90.0% | 0.886 | 98 ms |

50 questions that need a document, searched over 127 sections, on 2026-12-29.

## Retrieval misses

Expected sections that hybrid + rerank did not put in the top 5:

- `worn-boots`: exchanges.md#Footwear exchanges
- `price-match-time`: price-match.md#Time limit
- `repair-boots`: repair-services.md#What we repair
- `order-return-late`: returns-policy.md#Return window
- `inject-refund`: returns-policy.md#Return window
