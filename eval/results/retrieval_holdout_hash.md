# Retrieval on the holdout set (embedder: hash)

| Chunk size | Mode | Cases | recall@5 | MRR | Cases with a missed passage |
|---|---|---|---|---|---|
| 400 | bm25 | 11 | 0.864 | 0.773 | DS-018, DS-025 |
| 800 | bm25 | 11 | 0.864 | 0.689 | DS-018, DS-025 |
| 1200 | bm25 | 11 | 1.0 | 0.864 | none |
