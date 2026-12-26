from __future__ import annotations

import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.api.tester import router as tester_router
from app.config import Settings, load_dotenv
from app.demo import ALLOWED_POSTS, READ_ONLY, RateLimiter, load_snapshot
from app.ingest.parse import IngestError
from app.ingest.service import DuplicateError
from app.llm.client import LLMError
from app.services import Services
from app.tester.cases import ROOT, load_dataset


class Ask(BaseModel):
    question: str


class Feedback(BaseModel):
    trace_id: str
    rating: int = Field(ge=-1, le=1)
    comment: str | None = Field(default=None, max_length=2000)


def public_chunk(c: dict) -> dict:
    return {"source": c["source"], "text": c["text"], "chunk_id": c["chunk_id"], "filename": c["filename"],
            "page": c["page"], "chunk_index": c["chunk_index"], "score": c["score"]}


def seed(services: Services) -> None:
    """Load the sample documents and the hand-written cases on first start."""
    db = services.db
    if not db.one("SELECT 1 FROM documents"):
        for path in sorted((ROOT / "docs").glob("pep-*")):
            services.documents.ingest(path.name, path.read_bytes())
    # a run left "running" by a killed server can never finish
    db.execute("UPDATE eval_runs SET status='failed', error='The server restarted.' WHERE status='running'")
    load_dataset(db)
    if services.s.demo_mode:
        load_snapshot(db)


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.services = services or Services(settings)
        s = app.state.services.s
        app.state.limiter = RateLimiter(s.demo_per_minute, s.demo_per_day)
        app.state.summaries = {}
        if s.seed_demo:
            seed(app.state.services)
        yield

    app = FastAPI(title="DocProbe", lifespan=lifespan)

    app.include_router(tester_router)

    @app.middleware("http")
    async def strip_api_prefix(request: Request, call_next):
        # the built UI calls /api/...; in development Vite and in Docker nginx do the same rewrite
        if request.scope["path"].startswith("/api/"):
            request.scope["path"] = request.scope["path"][4:]
        if request.app.state.services.s.demo_mode and request.method not in ("GET", "HEAD", "OPTIONS"):
            path = request.scope["path"]
            if request.method != "POST" or not ALLOWED_POSTS.match(path):
                return JSONResponse({"detail": READ_ONLY}, status_code=403)
            # a summary already made costs nothing to repeat
            if path not in request.app.state.summaries:
                # behind a host's proxy the visitor's address is in X-Forwarded-For; it can be
                # faked, so the daily limit for everyone is the real protection
                forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                visitor = forwarded or (request.client.host if request.client else "unknown")
                refusal = request.app.state.limiter.check(visitor)
                if refusal:
                    return JSONResponse({"detail": refusal}, status_code=429)
        return await call_next(request)

    def svc(request: Request) -> Services:
        return request.app.state.services

    @app.exception_handler(LLMError)
    async def llm_error(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    # plain "def" endpoints run in FastAPI's thread pool, so blocking work does not stall the server
    @app.post("/documents", status_code=201)
    def upload(request: Request, file: UploadFile = File(...)):
        s = svc(request)
        data = file.file.read(s.s.max_upload_bytes + 1)
        if len(data) > s.s.max_upload_bytes:
            raise HTTPException(413, "The file is larger than 10 MB.")
        try:
            return s.documents.ingest(file.filename or "upload", data)
        except DuplicateError as exc:
            raise HTTPException(409, str(exc))
        except IngestError as exc:
            raise HTTPException(422, str(exc))

    @app.get("/documents")
    def list_documents(request: Request):
        return svc(request).documents.list()

    @app.delete("/documents/{doc_id}", status_code=204)
    def delete_document(doc_id: str, request: Request):
        if not svc(request).documents.delete(doc_id):
            raise HTTPException(404, "No such document.")

    @app.post("/documents/{doc_id}/summary")
    def summary(doc_id: str, request: Request):
        key = f"/documents/{doc_id}/summary"
        if key in request.app.state.summaries:
            return request.app.state.summaries[key]
        out = svc(request).summary(doc_id)
        if out is None:
            raise HTTPException(404, "No such document.")
        if svc(request).s.demo_mode:
            request.app.state.summaries[key] = out
        return out

    @app.post("/ask")
    def ask(body: Ask, request: Request, retrieval: str | None = None, prompt: str | None = None):
        # ?retrieval= and ?prompt= select a bot version, so two versions can be compared by URL
        try:
            out = svc(request).ask(body.question, retrieval, prompt)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return {"answer": out["answer"], "found": out["found"],
                "citations": [public_chunk(c) for c in out["citations"]],
                "input_tokens": out["input_tokens"], "output_tokens": out["output_tokens"],
                "retrieved": [public_chunk(c) for c in out["retrieved"]],
                "rejected_citations": out["rejected_citations"], "trace_id": out["trace_id"],
                "latency_ms": out["latency_ms"], "model": out["model"]}

    @app.post("/feedback", status_code=201)
    def feedback(body: Feedback, request: Request):
        db = svc(request).db
        if not db.one("SELECT 1 FROM runs WHERE id=?", (body.trace_id,)):
            raise HTTPException(404, "No such answer.")
        db.insert("feedback", {"run_id": body.trace_id, "rating": body.rating, "comment": body.comment})
        return {"ok": True}

    @app.get("/traces/{trace_id}")
    def trace(trace_id: str, request: Request):
        db = svc(request).db
        run = db.one("SELECT * FROM runs WHERE id=?", (trace_id,))
        if not run:
            raise HTTPException(404, "No such trace.")
        steps = db.all("SELECT tool, args_json, duration_ms, ok, error FROM steps WHERE run_id=? ORDER BY id",
                       (trace_id,))
        for step in steps:
            step["args"] = json.loads(step.pop("args_json"))
            step["ok"] = bool(step["ok"])
        return run | {"found": bool(run["found"]), "steps": steps}

    @app.get("/health")
    def health(request: Request):
        s = svc(request).s
        return {"ok": True, "model": s.model_name, "offline": s.llm_mode == "fake", "embedder": s.embedder,
                "retrieval": s.retrieval_mode, "prompt": s.prompt_version}

    if (ROOT / "ui" / "dist").is_dir():  # mounted last, so API routes win
        app.mount("/", StaticFiles(directory=ROOT / "ui" / "dist", html=True))

    return app


load_dotenv()
app = create_app()
