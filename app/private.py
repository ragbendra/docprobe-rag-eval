"""Temporary private documents: one visitor, one file, held in memory only.

Nothing here touches the shared database or search index. A file, its questions and its answers are
gone when the visitor removes it, after 30 idle minutes, or when the server restarts.
"""
from __future__ import annotations

import io
import secrets
import threading
import time
import uuid
import zipfile
from pathlib import PurePath

from rank_bm25 import BM25Okapi

from app.agent.graph import run_agent
from app.agent.tools import Toolbox
from app.config import Settings
from app.ingest.chunk import Chunk, chunk_pages
from app.ingest.clean import clean
from app.ingest.parse import IngestError, parse
from app.llm.client import LLMClient
from app.retrieval.store import fuse, tokenize

MAX_BYTES = 1024 * 1024
MAX_PAGES = 30
MAX_CHUNKS = 300
MAX_DOCX_UNZIPPED = 8 * 1024 * 1024
IDLE_SECONDS = 30 * 60
MAX_SESSIONS = 20
MAX_QUESTIONS = 15


class MemoryStore:
    """The parts of retrieval.Store the agent tools use, without writing anything to disk."""

    def __init__(self, chunks: list[Chunk], embedder):
        self.embedder = embedder
        self.chunks = chunks
        self.vectors = embedder.embed([c.text for c in chunks])
        self.bm25 = BM25Okapi([tokenize(c.text) or ["_"] for c in chunks])

    def document_chunks(self, doc_id: str) -> list[Chunk]:
        return [c for c in self.chunks if c.doc_id == doc_id]

    def search(self, query: str, k: int = 5, mode: str = "vector") -> list[tuple[Chunk, float]]:
        by_id = {c.id: c for c in self.chunks}
        vec, lex = [], []
        if mode in ("vector", "hybrid"):
            q = self.embedder.embed([query])[0]  # both embedders return unit vectors
            vec = sorted(((c.id, sum(a * b for a, b in zip(q, v))) for c, v in zip(self.chunks, self.vectors)),
                         key=lambda kv: -kv[1])
        if mode in ("bm25", "hybrid"):
            scores = self.bm25.get_scores(tokenize(query))
            lex = sorted(((c.id, float(s)) for c, s in zip(self.chunks, scores) if s > 0), key=lambda kv: -kv[1])
        ranked = vec if mode == "vector" else lex if mode == "bm25" else fuse(
            [[i for i, _ in vec], [i for i, _ in lex]])
        return [(by_id[i], score) for i, score in ranked[:k]]


class PrivateDocument:
    def __init__(self, filename: str, chunks: list[Chunk], embedder, now: float):
        self.filename, self.doc_id = filename, chunks[0].doc_id
        self.store = MemoryStore(chunks, embedder)
        self.last_used = now
        self.questions_left = MAX_QUESTIONS

    def list(self) -> list[dict]:
        return [{"id": self.doc_id, "filename": self.filename}]

    def info(self) -> dict:
        return {"filename": self.filename, "chunks": len(self.store.chunks),
                "questions_left": self.questions_left, "idle_minutes": IDLE_SECONDS // 60}


def read_chunks(filename: str, data: bytes, settings: Settings) -> list[Chunk]:
    if len(data) > MAX_BYTES:
        raise IngestError("The file is larger than 1 MB. Try a smaller one.")
    if PurePath(filename).suffix.lower() == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_DOCX_UNZIPPED:
                    raise IngestError("The DOCX is too large once unpacked. Try a smaller one.")
        except zipfile.BadZipFile as exc:
            raise IngestError("The DOCX is corrupt.") from exc
    pages = parse(filename, data)
    if len(pages) > MAX_PAGES:
        raise IngestError(f"The file has more than {MAX_PAGES} pages. Try a shorter one.")
    chunks = chunk_pages(uuid.uuid4().hex[:12], filename, clean(pages), settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        raise IngestError("The file contains no text after cleaning.")
    if len(chunks) > MAX_CHUNKS:
        raise IngestError("The file has too much text for the demo. Try a shorter one.")
    return chunks


class PrivateDocuments:
    def __init__(self, settings: Settings, embedder, llm: LLMClient, clock=time.monotonic):
        self.s, self.embedder, self.llm, self.clock = settings, embedder, llm, clock
        self.sessions: dict[str, PrivateDocument] = {}
        self.lock = threading.Lock()
        self.parsing = threading.Lock()  # one file at a time, so uploads cannot exhaust memory together

    def _expire(self) -> None:
        now = self.clock()
        for token in [t for t, d in self.sessions.items() if now - d.last_used > IDLE_SECONDS]:
            del self.sessions[token]

    def add(self, filename: str, data: bytes, replace: str = "") -> tuple[str, PrivateDocument]:
        filename = PurePath(filename.replace("\\", "/")).name[:100]
        with self.parsing:
            document = PrivateDocument(filename, read_chunks(filename, data, self.s), self.embedder, self.clock())
        with self.lock:
            self._expire()
            old = self.sessions.pop(replace, None)
            if old:  # replacing a file must not refill the question allowance
                document.questions_left = old.questions_left
            while len(self.sessions) >= MAX_SESSIONS:
                del self.sessions[min(self.sessions, key=lambda t: self.sessions[t].last_used)]
            token = secrets.token_urlsafe(24)
            self.sessions[token] = document
        return token, document

    def get(self, token: str) -> PrivateDocument | None:
        with self.lock:
            self._expire()
            document = self.sessions.get(token)
            if document:
                document.last_used = self.clock()
            return document

    def remove(self, token: str) -> None:
        with self.lock:
            self.sessions.pop(token, None)

    def ask(self, document: PrivateDocument, question: str) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("The question is empty.")
        if len(question) > self.s.max_question_chars:
            raise ValueError(f"The question is longer than {self.s.max_question_chars} characters.")
        with self.lock:
            if document.questions_left <= 0:
                raise ValueError("You have used all the questions for this demo file.")
            document.questions_left -= 1
        started = time.perf_counter()
        toolbox = Toolbox(document, self.llm, self.s, self.s.retrieval_mode)
        try:
            out = run_agent(self.llm, toolbox, question, self.s.prompt_version, self.s.max_tool_calls)
        except Exception:
            document.questions_left += 1  # a failed request is not the visitor's fault
            raise
        return out | {"latency_ms": int((time.perf_counter() - started) * 1000)}
