# Retrieval on the dev set (embedder: hash)

| Chunk size | Mode | Cases | recall@5 | MRR | Cases with a missed passage |
|---|---|---|---|---|---|
| 400 | bm25 | 19 | 0.842 | 0.721 | DS-007, DS-023, DS-035 |
| 800 | bm25 | 19 | 0.947 | 0.868 | DS-035 |
| 1200 | bm25 | 19 | 0.947 | 0.846 | DS-035 |
