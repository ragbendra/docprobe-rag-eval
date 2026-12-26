import asyncio
import json
from dataclasses import replace

import httpx
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.demo import READ_ONLY, RateLimiter, export_snapshot, load_snapshot
from app.services import Services
from app.tester.cases import load_dataset
from app.tester.report import run_report
from app.tester.runner import create_run, execute
from tests.conftest import DOC


def demo_app(services, tmp_path, **changes):
    settings = replace(services.s, demo_mode=True, seed_demo=False, data_dir=str(tmp_path / "demo"), **changes)
    return create_app(services=Services(settings))


def test_demo_blocks_writes(services, tmp_path):
    with TestClient(demo_app(services, tmp_path)) as client:
        for method, path in [("POST", "/documents"), ("POST", "/api/documents"), ("DELETE", "/documents/x"),
                             ("POST", "/cases/generate"), ("PATCH", "/cases/x"), ("POST", "/runs-eval"),
                             ("POST", "/runs-eval/x/stop"), ("POST", "/results/1/override")]:
            response = client.request(method, path)
            assert (response.status_code, response.json()["detail"]) == (403, READ_ONLY), path
        assert client.get("/documents").status_code == 200
        assert client.post("/ask", json={"question": "anything?"}).status_code == 200
        assert client.get("/config").json()["demo"] is True


def test_demo_limits_questions(services, tmp_path):
    with TestClient(demo_app(services, tmp_path, demo_per_minute=2)) as client:
        codes = [client.post("/ask", json={"question": "anything?"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_daily_limit_covers_all_visitors():
    now = [0.0]
    limiter = RateLimiter(per_minute=5, per_day=2, clock=lambda: now[0])
    assert limiter.check("a") is None and limiter.check("b") is None
    assert "daily limit" in limiter.check("c")
    now[0] = 86401
    assert limiter.check("c") is None


def test_snapshot_restores_runs_and_traces(services, tmp_path):
    services.documents.ingest("policy.txt", DOC)
    load_dataset(services.db)
    app = create_app(services=services)
    app.state.services, app.state.limiter, app.state.summaries = services, None, {}
    case_id = services.db.one("SELECT id FROM cases LIMIT 1")["id"]
    run_id = create_run(services.db, services.llm, label="sample", target_url="http://bot/ask",
                        case_ids=[case_id], config={})
    asyncio.run(execute(services.db, services.llm, run_id, transport=httpx.ASGITransport(app=app)))

    path = tmp_path / "sample.json"
    path.write_text(json.dumps(export_snapshot(services.db, [run_id])))
    fresh = Services(replace(services.s, data_dir=str(tmp_path / "fresh"))).db

    assert load_snapshot(fresh, path) == 1
    assert load_snapshot(fresh, path) == 0  # never loaded twice
    report = run_report(fresh, services.s, run_id)
    assert report["completed"] == 1
    trace_id = report["results"][0]["response"]["trace_id"]
    assert fresh.one("SELECT 1 FROM steps WHERE run_id=?", (trace_id,))
