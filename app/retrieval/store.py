"""Chroma holds the vectors and the chunk text; the BM25 index is rebuilt from Chroma
whenever documents change, so there is only one source of truth."""
from __future__ import annotations

import hashlib
import re
import threading

import chromadb
from chromadb.config import Settings as ChromaSettings
from rank_bm25 import BM25Okapi

from app.ingest.chunk import Chunk

RRF_K = 60
MODES = ("vector", "bm25", "hybrid")


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


def fuse(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: needs only ranks, so BM25 and cosine scores never have to be compared."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))


class Store:
    def __init__(self, path: str, embedder):
        self.embedder = embedder
        client = chromadb.PersistentClient(path=path, settings=ChromaSettings(anonymized_telemetry=False))
        # one collection per embedding model, so vectors from different models never mix
        name = "chunks_" + hashlib.sha1(embedder.name.encode()).hexdigest()[:10]
        self.col = client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"}, embedding_function=None)
        self.lock = threading.RLock()
        self._rebuild()

    def _rebuild(self) -> None:
        got = self.col.get(include=["documents", "metadatas"])
        self.chunks = {
            i: Chunk(i, m["doc_id"], m["filename"], None if m["page"] < 0 else m["page"], m["index"], d)
            for i, d, m in zip(got["ids"], got["documents"], got["metadatas"])}
        self.ids = sorted(self.chunks)
        self.bm25 = BM25Okapi([tokenize(self.chunks[i].text) or ["_"] for i in self.ids]) if self.ids else None

    def add(self, chunks: list[Chunk]) -> None:
        with self.lock:
            for start in range(0, len(chunks), 100):
                batch = chunks[start:start + 100]
                self.col.add(
                    ids=[c.id for c in batch], documents=[c.text for c in batch],
                    embeddings=self.embedder.embed([c.text for c in batch]),
                    metadatas=[{"doc_id": c.doc_id, "filename": c.filename,
                                "page": -1 if c.page is None else c.page, "index": c.index} for c in batch])
            self._rebuild()

    def delete(self, doc_id: str) -> None:
        with self.lock:
            self.col.delete(where={"doc_id": doc_id})
            self._rebuild()

    def document_chunks(self, doc_id: str) -> list[Chunk]:
        with self.lock:
            return sorted((c for c in self.chunks.values() if c.doc_id == doc_id), key=lambda c: c.index)

    def search(self, query: str, k: int = 5, mode: str = "vector") -> list[tuple[Chunk, float]]:
        if mode not in MODES:
            raise ValueError(f"retrieval mode must be one of {MODES}")
        with self.lock:
            if not self.ids:
                return []
            depth = min(len(self.ids), max(k * 4, 20))
            vec: list[tuple[str, float]] = []
            lex: list[tuple[str, float]] = []
            if mode in ("vector", "hybrid"):
                got = self.col.query(query_embeddings=self.embedder.embed([query]), n_results=depth,
                                     include=["distances"])
                vec = [(i, 1.0 - d) for i, d in zip(got["ids"][0], got["distances"][0])]
            if mode in ("bm25", "hybrid"):
                scores = self.bm25.get_scores(tokenize(query))
                top = sorted(zip(self.ids, scores), key=lambda kv: (-kv[1], kv[0]))[:depth]
                lex = [(i, float(s)) for i, s in top if s > 0]
            ranked = vec if mode == "vector" else lex if mode == "bm25" else fuse(
                [[i for i, _ in vec], [i for i, _ in lex]])
            return [(self.chunks[i], score) for i, score in ranked[:k]]
