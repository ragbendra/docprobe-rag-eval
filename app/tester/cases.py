from __future__ import annotations

import json
from pathlib import Path

from app.db.database import Database, now

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "eval" / "cases.jsonl"


def read_dataset(path: Path = DATASET) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def decode(row: dict) -> dict:
    row["expected_sources"] = json.loads(row["expected_sources"])
    row["answerable"] = bool(row["answerable"])
    row["attachment"] = json.loads(row["attachment"]) if row.get("attachment") else None
    return row


def get_case(db: Database, case_id: str) -> dict | None:
    row = db.one("SELECT * FROM cases WHERE id=?", (case_id,))
    return decode(row) if row else None


def list_cases(db: Database, status: str | None = None) -> list[dict]:
    where, params = (" WHERE status=?", (status,)) if status else ("", ())
    return [decode(r) for r in db.all(f"SELECT * FROM cases{where} ORDER BY created_at, id", params)]


def save_case(db: Database, case: dict, *, status: str, origin: str) -> None:
    db.insert("cases", {
        "id": case["id"], "type": case["type"], "question": case["question"],
        "expected_answer": case.get("expected_answer", ""),
        "expected_sources": json.dumps(case.get("expected_sources", [])),
        "answerable": int(case.get("answerable", True)), "status": status, "origin": origin,
        "split": case.get("split"), "expected_tool": case.get("expected_tool"), "canary": case.get("canary"),
        "attachment": json.dumps(case["attachment"]) if case.get("attachment") else None, "created_at": now()})


def load_dataset(db: Database) -> int:
    """The hand-written set ships approved; generated cases always start as pending."""
    added = 0
    for case in read_dataset():
        if not db.one("SELECT 1 FROM cases WHERE id=?", (case["id"],)):
            save_case(db, case, status="approved", origin="dataset")
            added += 1
    return added
