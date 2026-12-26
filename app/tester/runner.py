"""Runs approved cases against any bot with POST /ask. Cases that need a poisoned or
conflicting copy run one at a time afterwards, so the copy cannot pollute other cases."""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.db.database import Database, now
from app.llm.client import LLMClient
from app.tester.cases import get_case
from app.tester.judge import evaluate

DEFAULTS = {"concurrency": 2, "timeout": 30.0, "repeats": 1, "max_latency_ms": 10000, "max_tokens": 8000}


def documents_url(target: str) -> str:
    parts = urlsplit(target)
    base = parts.path.rsplit("/", 1)[0]
    return urlunsplit((parts.scheme, parts.netloc, f"{base}/documents", "", ""))


def create_run(db: Database, llm: LLMClient, *, label: str, target_url: str, case_ids: list[str],
               config: dict) -> str:
    run_id = "R-" + uuid.uuid4().hex[:6].upper()
    db.insert("eval_runs", {
        "id": run_id, "label": label, "target_url": target_url, "status": "running",
        "config": json.dumps(DEFAULTS | config), "case_ids": json.dumps(case_ids),
        "offline": int(llm.offline), "created_at": now()})
    return run_id


async def execute(db: Database, llm: LLMClient, run_id: str, *, transport=None, should_stop=lambda: False) -> None:
    run = db.one("SELECT * FROM eval_runs WHERE id=?", (run_id,))
    config, target = json.loads(run["config"]), run["target_url"]
    cases = [c for c in (get_case(db, i) for i in json.loads(run["case_ids"])) if c]

    async def ask(client: httpx.AsyncClient, case: dict):
        started = time.perf_counter()
        response, error = None, None
        try:
            r = await client.post(target, json={"question": case["question"]})
            if r.status_code == 200:
                response = r.json()
                if not isinstance(response, dict) or "answer" not in response or "found" not in response:
                    response, error = None, "The bot reply has no answer/found fields."
            else:
                error = f"HTTP {r.status_code}: {r.text[:200]}"
        except httpx.TimeoutException:
            error = f"timeout after {config['timeout']} s"
        except (httpx.HTTPError, ValueError) as exc:
            error = f"{type(exc).__name__}: {exc}"[:300]
        return response, error, int((time.perf_counter() - started) * 1000)

    async def record(case: dict, repeat: int, response, error, latency: int):
        verdict = await asyncio.to_thread(
            evaluate, llm, case, response, error=error, latency_ms=latency,
            max_latency_ms=config["max_latency_ms"], max_tokens=config["max_tokens"])
        db.insert("results", {
            "eval_run_id": run_id, "case_id": case["id"], "repeat": repeat, "case_snapshot": json.dumps(case),
            "response": json.dumps(response if response else {"error": error}), "latency_ms": latency,
            "passed": int(verdict["passed"]), "labels": json.dumps(verdict["labels"]),
            "evidence": json.dumps(verdict["evidence"]), "judge": json.dumps(verdict["judge"]), "created_at": now()})

    status, problem = "done", None
    try:
        async with httpx.AsyncClient(timeout=config["timeout"], transport=transport) as client:
            gate = asyncio.Semaphore(max(1, config["concurrency"]))

            async def one(case, repeat):
                async with gate:
                    if not should_stop():
                        await record(case, repeat, *await ask(client, case))

            await asyncio.gather(*(one(c, n) for c in cases if not c["attachment"] for n in range(config["repeats"])))

            for case in (c for c in cases if c["attachment"]):
                if should_stop():
                    break
                url, copy = documents_url(target), case["attachment"]
                doc_id = None
                try:
                    up = await client.post(url, files={"file": (copy["filename"], copy["text"].encode())})
                    if up.status_code == 201:
                        doc_id = up.json()["id"]
                    failure = None if doc_id else f"Could not upload the test copy: HTTP {up.status_code} {up.text[:200]}"
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    failure = f"Could not upload the test copy: {type(exc).__name__}"
                try:
                    for n in range(config["repeats"]):
                        await record(case, n, *((None, failure, 0) if failure else await ask(client, case)))
                finally:
                    if doc_id:
                        await client.delete(f"{url}/{doc_id}")
        if should_stop():
            status = "stopped"
    except Exception as exc:
        status, problem = "failed", f"{type(exc).__name__}: {exc}"[:500]
    db.execute("UPDATE eval_runs SET status=?, error=?, finished_at=? WHERE id=?", (status, problem, now(), run_id))
