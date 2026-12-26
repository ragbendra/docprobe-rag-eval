from __future__ import annotations

import json
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.api.tester import router as tester_router
from app.config import Settings, load_dotenv
from app.demo import ALLOWED_POSTS, READ_ONLY, RateLimiter, load_snapshot
from app.ingest.parse import IngestError
from app.ingest.service import DuplicateError
from app.llm.client import LLMError
from app.private import MAX_BYTES, PrivateDocuments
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
        services_ = app.state.services
        app.state.private = PrivateDocuments(s, services_.store.embedder, services_.llm)
        app.state.uploads = RateLimiter(3, 100)
        if s.seed_demo:
            seed(app.state.services)
        yield

    app = FastAPI(title="DocProbe", lifespan=lifespan)

    app.include_router(tester_router)

    def visitor_of(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        return forwarded or (request.client.host if request.client else "unknown")

    @app.exception_handler(Exception)
    async def unexpected(_, exc):
        ref = uuid.uuid4().hex[:8]
        logging.getLogger("docprobe").error("unexpected error %s", ref, exc_info=exc)
        return JSONResponse({"detail": f"Something went wrong on the server. Reference: {ref}."}, status_code=500)

    @app.middleware("http")
    async def strip_api_prefix(request: Request, call_next):
        # the built UI calls /api/...; in development Vite and in Docker nginx do the same rewrite
        if request.scope["path"].startswith("/api/"):
            request.scope["path"] = request.scope["path"][4:]
        path = request.scope["path"]
        if path == "/private" and request.method == "POST":
            # refused before the body is read, so a large upload is never written to disk
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > MAX_BYTES + 4096:
                return JSONResponse({"detail": "The file is larger than 1 MB. Try a smaller one."}, status_code=413)
        if request.app.state.services.s.demo_mode and path == "/private" and request.method == "POST":
            refusal = request.app.state.uploads.check(visitor_of(request))
            if refusal:
                return JSONResponse({"detail": refusal}, status_code=429)
        elif (request.app.state.services.s.demo_mode and request.method not in ("GET", "HEAD", "OPTIONS")
                and not (path == "/private" and request.method == "DELETE")):
            if request.method != "POST" or not ALLOWED_POSTS.match(path):
                return JSONResponse({"detail": READ_ONLY}, status_code=403)
            # a summary already made costs nothing to repeat
            if path not in request.app.state.summaries:
                # behind a host's proxy the visitor's address is in X-Forwarded-For; it can be
                # faked, so the daily limit for everyone is the real protection
                refusal = request.app.state.limiter.check(visitor_of(request))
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

    def private_document(request: Request, token: str):
        document = request.app.state.private.get(token)
        if not document:
            raise HTTPException(410, "Your file is no longer on the server. Upload it again.")
        return document

    @app.post("/private", status_code=201)
    def private_upload(request: Request, file: UploadFile = File(...), x_session: str = Header("")):
        try:
            token, document = request.app.state.private.add(
                file.filename or "upload", file.file.read(MAX_BYTES + 1), replace=x_session)
        except IngestError as exc:
            raise HTTPException(422, str(exc))
        return {"session": token} | document.info()

    @app.get("/private")
    def private_status(request: Request, x_session: str = Header("")):
        return private_document(request, x_session).info()

    @app.delete("/private", status_code=204)
    def private_remove(request: Request, x_session: str = Header("")):
        request.app.state.private.remove(x_session)

    @app.post("/private/ask")
    def private_ask(body: Ask, request: Request, x_session: str = Header("")):
        document = private_document(request, x_session)
        try:
            out = request.app.state.private.ask(document, body.question)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        return {"answer": out["answer"], "found": out["found"], "latency_ms": out["latency_ms"],
                "citations": [public_chunk(c) for c in out["citations"]],
                "questions_left": document.questions_left}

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
