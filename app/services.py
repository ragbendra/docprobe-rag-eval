"""Wires the parts together once, for the API, the CLI and the tests."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from app.agent.graph import run_agent
from app.agent.summarize import merge_chunks, summarize
from app.agent.tools import Toolbox
from app.config import Settings
from app.db.database import Database, now
from app.ingest.service import Documents
from app.llm.client import LLMClient
from app.retrieval.embed import make_embedder
from app.retrieval.store import MODES, Store


class Services:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or Settings()
        root = Path(self.s.data_dir)
        root.mkdir(parents=True, exist_ok=True)
        self.db = Database(root / "docprobe.db")
        self.store = Store(str(root / "chroma"), make_embedder(self.s))
        self.documents = Documents(self.s, self.db, self.store)
        self.llm = LLMClient(self.s)

    def ask(self, question: str, retrieval: str | None = None, prompt: str | None = None) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("The question is empty.")
        if len(question) > self.s.max_question_chars:
            raise ValueError(f"The question is longer than {self.s.max_question_chars} characters.")
        mode, prompt = retrieval or self.s.retrieval_mode, prompt or self.s.prompt_version
        if mode not in MODES or prompt not in ("v1", "v2"):
            raise ValueError("Unknown retrieval mode or prompt version.")
        started = time.perf_counter()
        toolbox = Toolbox(self.documents, self.llm, self.s, mode)
        out = run_agent(self.llm, toolbox, question, prompt, self.s.max_tool_calls)
        latency = int((time.perf_counter() - started) * 1000)
        trace_id = uuid.uuid4().hex[:12]
        self.db.insert("runs", {
            "id": trace_id, "question": question, "answer": out["answer"], "found": int(out["found"]),
            "latency_ms": latency, "input_tokens": out["input_tokens"], "output_tokens": out["output_tokens"],
            "model": self.s.model_name, "prompt_version": prompt, "created_at": now()})
        for step in out["steps"]:
            self.db.insert("steps", {
                "run_id": trace_id, "tool": step["tool"], "args_json": step["args"],
                "duration_ms": step["duration_ms"], "ok": int(step["ok"]), "error": step["error"]})
        return out | {"trace_id": trace_id, "latency_ms": latency, "model": self.s.model_name,
                      "prompt_version": prompt, "retrieval_mode": mode}

    def summary(self, doc_id: str) -> dict | None:
        chunks = self.store.document_chunks(doc_id)
        if not chunks:
            return None
        return summarize(self.llm, merge_chunks([c.text for c in chunks]))
