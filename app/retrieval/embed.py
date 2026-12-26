from __future__ import annotations

import hashlib
import math

from app.config import Settings
from app.llm.fake import words


class HashEmbedder:
    """Offline stand-in: hashes words into buckets. Lexical only, no meaning."""
    name = "hash"
    dim = 512

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            v = [0.0] * self.dim
            for w in words(text):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v] if any(v) else [1.0 / math.sqrt(self.dim)] * self.dim)
        return out


class SentenceTransformerEmbedder:
    def __init__(self, model: str):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError("EMBEDDER=sentence-transformers needs: pip install -r requirements-embed.txt") from exc
        self.name = model
        self.model = SentenceTransformer(model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(texts, normalize_embeddings=True).tolist()


def make_embedder(s: Settings):
    if s.embedder == "hash":
        return HashEmbedder()
    if s.embedder == "sentence-transformers":
        return SentenceTransformerEmbedder(s.embed_model)
    raise RuntimeError(f"Unknown EMBEDDER: {s.embedder}")
