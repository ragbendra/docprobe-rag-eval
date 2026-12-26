"""Tester endpoints (T5). One evaluation runs at a time, because test copies are uploaded
into the target bot's index while a run is active."""
from __future__ import annotations

import asyncio
import json
import os
import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.db.database import now
from app.tester import cases as case_store
from app.tester.generate import TYPES, generate
from app.tester.judge import LABELS
from app.tester.report import compare, run_report
from app.tester.runner import create_run, execute

router = APIRouter()
_active: dict[str, threading.Event] = {}
_lock = threading.Lock()


class Generate(BaseModel):
    document_ids: list[str] = []
    types: list[str] = Field(default_factory=lambda: list(TYPES))
    per_type: int = Field(default=2, ge=1, le=10)


class CaseUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(pending|approved|rejected)$")
    question: str | None = Field(default=None, min_length=1, max_length=2000)
    expected_answer: str | None = Field(default=None, max_length=4000)


class StartRun(BaseModel):
    label: str = Field(default="", max_length=80)
    target_url: str | None = Field(default=None, max_length=500, pattern="^https?://")
    case_ids: list[str] | None = None
    concurrency: int = Field(default=2, ge=1, le=20)
    timeout: float = Field(default=30, gt=0, le=300)
    repeats: int = Field(default=1, ge=1, le=10)
    max_latency_ms: int = Field(default=10000, ge=1)
    max_tokens: int = Field(default=8000, ge=1)


class Override(BaseModel):
    passed: bool
    labels: list[str] = []
    comment: str = Field(default="", max_length=2000)


def default_target() -> str:
    return os.environ.get("TARGET_URL") or "http://127.0.0.1:8000/ask"


@router.get("/config")
def config(request: Request):
    s = request.app.state.services.s
    return {"target_url": default_target(), "model": s.model_name, "offline": s.llm_mode == "fake",
            "embedder": s.embedder, "retrieval": s.retrieval_mode, "prompt": s.prompt_version,
            "demo": s.demo_mode, "types": TYPES, "labels": LABELS}


@router.get("/cases")
def cases(request: Request, status: str | None = None):
    rows = case_store.list_cases(request.app.state.services.db, status)
    for row in rows:
        if row["attachment"]:
            row["attachment"] = {"filename": row["attachment"]["filename"]}
    return rows


@router.post("/cases/generate", status_code=201)
def make_cases(body: Generate, request: Request):
    services = request.app.state.services
    if set(body.types) - set(TYPES):
        raise HTTPException(422, "Unknown attack type.")
    made = generate(services, body.document_ids, body.types, body.per_type)
    if not made:
        raise HTTPException(409, "No cases could be generated. Upload a document first.")
    for case in made:
        case_store.save_case(services.db, case, status="pending", origin="generated")
    return {"created": [c["id"] for c in made]}


@router.patch("/cases/{case_id}")
def update_case(case_id: str, body: CaseUpdate, request: Request):
    db = request.app.state.services.db
    if not case_store.get_case(db, case_id):
        raise HTTPException(404, "No such case.")
    for column, value in body.model_dump(exclude_none=True).items():
        db.execute(f"UPDATE cases SET {column}=? WHERE id=?", (value, case_id))  # column names are fixed by the model
    return {"ok": True}


@router.post("/runs-eval", status_code=202)
def start(body: StartRun, request: Request):
    services = request.app.state.services
    approved = [c["id"] for c in case_store.list_cases(services.db, "approved")]
    ids = [i for i in body.case_ids if i in set(approved)] if body.case_ids is not None else approved
    if not ids:
        raise HTTPException(409, "No approved cases to run.")
    with _lock:
        if _active:
            raise HTTPException(409, f"Run {next(iter(_active))} is still in progress.")
        label = body.label or f"{services.s.retrieval_mode} · {services.s.prompt_version}"
        run_id = create_run(services.db, services.llm, label=label, case_ids=ids,
                            target_url=body.target_url or default_target(),
                            config=body.model_dump(include={"concurrency", "timeout", "repeats",
                                                            "max_latency_ms", "max_tokens"}))
        stop = _active[run_id] = threading.Event()

    def work():
        try:
            asyncio.run(execute(services.db, services.llm, run_id, should_stop=stop.is_set))
        finally:
            _active.pop(run_id, None)

    threading.Thread(target=work, daemon=True).start()
    return {"id": run_id}


@router.post("/runs-eval/{run_id}/stop")
def stop_run(run_id: str):
    event = _active.get(run_id)
    if not event:
        raise HTTPException(409, "That run is not in progress.")
    event.set()
    return {"ok": True}


@router.get("/runs-eval")
def list_runs(request: Request):
    services = request.app.state.services
    out = []
    for row in services.db.all("SELECT id FROM eval_runs ORDER BY created_at DESC, rowid DESC"):
        report = run_report(services.db, services.s, row["id"])
        report.pop("results")
        out.append(report)
    return out


@router.get("/runs-eval/{run_id}")
def one_run(run_id: str, request: Request):
    services = request.app.state.services
    report = run_report(services.db, services.s, run_id)
    if not report:
        raise HTTPException(404, "No such run.")
    for r in report["results"]:
        if r["case"].get("attachment"):
            r["case"]["attachment"] = {"filename": r["case"]["attachment"]["filename"]}
    return report


@router.post("/results/{result_id}/override", status_code=201)
def override(result_id: int, body: Override, request: Request):
    db = request.app.state.services.db
    if not db.one("SELECT 1 FROM results WHERE id=?", (result_id,)):
        raise HTTPException(404, "No such result.")
    if set(body.labels) - set(LABELS):
        raise HTTPException(422, "Unknown label.")
    db.insert("overrides", {"result_id": result_id, "passed": int(body.passed),
                            "labels": json.dumps([] if body.passed else body.labels),
                            "comment": body.comment, "created_at": now()})
    return {"ok": True}


@router.get("/compare")
def compare_runs(a: str, b: str, request: Request):
    services = request.app.state.services
    out = compare(services.db, services.s, a, b)
    if not out:
        raise HTTPException(404, "No such run.")
    return out
