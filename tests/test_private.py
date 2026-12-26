from dataclasses import replace

from fastapi.testclient import TestClient

from app.api.main import create_app
from app.private import IDLE_SECONDS, MAX_BYTES, MAX_QUESTIONS, PrivateDocuments
from app.services import Services
from tests.conftest import DOC

QUESTION = {"question": "How many days of annual leave do employees receive?"}


def client_for(services, tmp_path):
    settings = replace(services.s, demo_mode=True, seed_demo=False, data_dir=str(tmp_path / "demo"),
                       demo_per_minute=100)
    return TestClient(create_app(services=Services(settings)))


def upload(client, name="leave.txt", data=DOC, **headers):
    return client.post("/private", files={"file": (name, data)}, headers=headers)


def test_private_file_answers_and_stays_private(services, tmp_path):
    with client_for(services, tmp_path) as client:
        token = upload(client).json()["session"]
        mine = client.post("/private/ask", json=QUESTION, headers={"X-Session": token}).json()
        assert mine["found"] and "18 days" in mine["answer"]
        assert mine["questions_left"] == MAX_QUESTIONS - 1
        # nobody else can see it: not in the shared list, search, or another session
        assert client.get("/documents").json() == []
        assert client.post("/ask", json=QUESTION).json()["found"] is False
        assert client.post("/private/ask", json=QUESTION, headers={"X-Session": "guess"}).status_code == 410
        app_db = client.app.state.services.db
        assert app_db.one("SELECT COUNT(*) AS n FROM runs")["n"] == 1  # only the shared /ask was logged
        assert client.delete("/private", headers={"X-Session": token}).status_code == 204
        assert client.get("/private", headers={"X-Session": token}).status_code == 410


def test_private_upload_limits(services, tmp_path):
    with client_for(services, tmp_path) as client:
        assert upload(client, data=b"x" * (MAX_BYTES + 10000)).status_code == 413
        assert upload(client, name="a.exe").status_code == 422
        assert upload(client, name="a.pdf", data=b"not a pdf").status_code == 422
        assert upload(client).status_code == 201
        assert upload(client).status_code == 429  # three uploads a minute per visitor


def test_replacing_a_file_does_not_refill_questions(services):
    private = PrivateDocuments(services.s, services.store.embedder, services.llm)
    token, first = private.add("a.txt", DOC)
    private.ask(first, "annual leave days")
    _, second = private.add("b.txt", DOC, replace=token)
    assert second.questions_left == MAX_QUESTIONS - 1 and private.get(token) is None


def test_idle_files_are_deleted(services):
    now = [0.0]
    private = PrivateDocuments(services.s, services.store.embedder, services.llm, clock=lambda: now[0])
    token, _ = private.add("a.txt", DOC)
    now[0] = IDLE_SECONDS + 1
    assert private.get(token) is None and private.sessions == {}
