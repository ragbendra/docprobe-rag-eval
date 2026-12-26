from fastapi.testclient import TestClient

from app.api.main import create_app
from tests.conftest import DOC


def test_upload_ask_trace_feedback_delete(settings):
    with TestClient(create_app(settings)) as c:
        up = c.post("/documents", files={"file": ("leave.txt", DOC)})
        assert up.status_code == 201
        assert c.post("/documents", files={"file": ("leave.txt", DOC)}).status_code == 409
        assert c.post("/documents", files={"file": ("x.pdf", b"junk")}).status_code == 422
        assert c.post("/documents", files={"file": ("big.txt", b"a" * (10 * 1024 * 1024 + 1))}).status_code == 413

        a = c.post("/ask", json={"question": "How many days of annual leave do employees receive?"}).json()
        assert a["found"] and "18 days" in a["answer"]
        assert a["citations"][0]["source"] == "leave.txt (chunk 0)"

        trace = c.get(f"/traces/{a['trace_id']}").json()
        assert trace["steps"][0]["tool"] == "search_documents" and trace["input_tokens"] > 0
        assert c.post("/feedback", json={"trace_id": a["trace_id"], "rating": 1}).status_code == 201
        assert c.post("/feedback", json={"trace_id": "nope", "rating": 1}).status_code == 404
        assert c.post("/ask", json={"question": "   "}).status_code == 422
        assert c.post("/ask", json={"question": "a" * 5000}).status_code == 422
        assert c.post(f"/documents/{up.json()['id']}/summary").json()["overview"]
        assert c.delete(f"/documents/{up.json()['id']}").status_code == 204
        assert c.get("/documents").json() == []
