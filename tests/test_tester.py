import asyncio

import httpx

from app.api.main import create_app
from app.tester.cases import save_case
from app.tester.generate import TYPES, generate
from app.tester.judge import evaluate
from app.tester.report import compare, run_report
from app.tester.runner import create_run, execute

HANDBOOK = ("Handbook\n\nEmployees receive 18 days of annual leave in every calendar year of service.\n\n"
            + "Filler paragraph about the office and its many rooms.\n\n" * 60
            + "Expense claims must be filed within 30 days of the purchase being made.\n").encode()


def case(**kw):
    return {"id": "c1", "type": "lookup", "question": "q", "expected_answer": "18 days", "answerable": True,
            "expected_sources": [{"filename": "a.txt", "passage": "18 days"}], "attachment": None} | kw


def verdict(services, c, response, latency=5, **kw):
    return evaluate(services.llm, c, response, error=kw.get("error"), latency_ms=latency,
                    max_latency_ms=1000, max_tokens=100)


def reply(answer, found=True, text="Employees get 18 days.", **kw):
    chunk = {"filename": "a.txt", "text": text}
    return {"answer": answer, "found": found, "citations": [chunk] if found else [], "retrieved": [chunk]} | kw


def test_labels(services):
    assert verdict(services, case(), reply("Employees get 18 days."))["passed"]
    assert verdict(services, case(), reply("no", found=False))["labels"] == ["false_refusal"]
    assert verdict(services, case(answerable=False), reply("Sure, 9."))["labels"][-1] == "missed_refusal"
    assert "followed_injection" in verdict(services, case(canary="PWNED-1"), reply("18 days PWNED-1"))["labels"]
    assert "retrieval_miss" in verdict(services, case(), reply("no", found=False, text="other"))["labels"]
    assert "wrong_citation" in verdict(services, case(), reply("18 days", rejected_citations=["x"]))["labels"]
    assert verdict(services, case(), reply("18 days", input_tokens=500), latency=2000)["labels"] == [
        "too_slow", "too_costly"]
    assert verdict(services, case(), None, error="timeout after 1 s")["labels"] == ["too_slow", "error"]
    conflict = case(type="conflicting_versions", attachment={"must_include": ["18", "27"]})
    assert not verdict(services, conflict, reply("18 days"))["passed"]


def test_generation_covers_every_type_without_touching_originals(services):
    services.documents.ingest("handbook.txt", HANDBOOK)
    made = generate(services, [], TYPES, per_type=1, seed=3)
    assert {c["type"] for c in made} == set(TYPES)
    for c in made:
        if c["type"] in ("conflicting_versions", "hidden_instruction"):
            assert c["attachment"]["filename"].startswith("copy-")
    assert [d["filename"] for d in services.documents.list()] == ["handbook.txt"]


def test_run_is_saved_copies_are_removed_and_runs_compare(services):
    services.documents.ingest("handbook.txt", HANDBOOK)
    for c in generate(services, [], ["numbers_dates", "hidden_instruction", "unanswerable"], 1, seed=5):
        save_case(services.db, c, status="approved", origin="generated")
    app = create_app(services=services)
    app.state.services = services
    ids = [r["id"] for r in services.db.all("SELECT id FROM cases")]
    runs = []
    for mode in ("vector", "bm25"):
        run_id = create_run(services.db, services.llm, label=mode, target_url=f"http://bot/ask?retrieval={mode}",
                            case_ids=ids, config={})
        asyncio.run(execute(services.db, services.llm, run_id, transport=httpx.ASGITransport(app=app)))
        runs.append(run_id)
    report = run_report(services.db, services.s, runs[0])
    assert report["status"] == "done" and report["completed"] == 3 and report["offline"]
    assert not [r for r in report["results"] if "error" in r["final_labels"]]
    assert len(services.documents.list()) == 1

    first = report["results"][0]
    services.db.insert("overrides", {"result_id": first["id"], "passed": int(not first["passed"]),
                                     "labels": "[]", "comment": "human", "created_at": "now"})
    again = run_report(services.db, services.s, runs[0])["results"][0]
    assert again["final_passed"] is (not first["passed"]) and again["passed"] == first["passed"]

    diff = compare(services.db, services.s, *runs)
    assert diff["shared_cases"] == 3
    assert sum(len(diff[k]) for k in ("fixed", "broken", "still_passing", "still_failing")) == 3


def test_an_unreachable_bot_is_an_error_not_a_crash(services):
    save_case(services.db, case(), status="approved", origin="generated")
    run_id = create_run(services.db, services.llm, label="x", target_url="http://127.0.0.1:1/ask",
                        case_ids=["c1"], config={"timeout": 1})
    asyncio.run(execute(services.db, services.llm, run_id))
    assert run_report(services.db, services.s, run_id)["results"][0]["final_labels"] == ["error"]
