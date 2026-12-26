"""Public demo mode (DEMO_MODE=true). There is no login, so visitors may only read and ask questions.

Allowed writes are rate limited per visitor and across all visitors. The counters live in memory
and reset when the server restarts.
"""
from __future__ import annotations

import json
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from app.db.database import Database

SNAPSHOT = Path(__file__).resolve().parents[1] / "demo" / "sample.json"
ALLOWED_POSTS = re.compile(r"^/(ask|private/ask|feedback|documents/[^/]+/summary)$")
READ_ONLY = "This is a read-only demo. Run DocProbe yourself to upload files, change cases or start tests."
TABLES = ("eval_runs", "results", "overrides", "runs", "steps")  # parents before children


class RateLimiter:
    def __init__(self, per_minute: int, per_day: int, clock=time.monotonic):
        self.per_minute, self.per_day, self.clock = per_minute, per_day, clock
        self.visitors: dict[str, deque] = defaultdict(deque)
        self.everyone: deque = deque()

    def check(self, visitor: str) -> str | None:
        """Records one request, or returns why it is refused."""
        now = self.clock()
        while self.everyone and now - self.everyone[0] >= 86400:
            self.everyone.popleft()
        if len(self.everyone) >= self.per_day:
            return "The demo has reached its daily limit. Please try again tomorrow."
        recent = self.visitors[visitor]
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= self.per_minute:
            return "Too many requests. Wait a minute and try again."
        recent.append(now)
        self.everyone.append(now)
        return None


def export_snapshot(db: Database, run_ids: list[str]) -> dict:
    """The chosen test runs with their results and agent traces. Visitor questions are not included."""
    marks = ",".join("?" * len(run_ids))
    out = {
        "eval_runs": db.all(f"SELECT * FROM eval_runs WHERE id IN ({marks})", tuple(run_ids)),
        "results": db.all(f"SELECT * FROM results WHERE eval_run_id IN ({marks}) ORDER BY id", tuple(run_ids)),
    }
    result_ids = {r["id"] for r in out["results"]}
    out["overrides"] = [o for o in db.all("SELECT * FROM overrides ORDER BY id") if o["result_id"] in result_ids]
    traces = {(json.loads(r["response"]) or {}).get("trace_id") for r in out["results"] if r["response"]} - {None}
    out["runs"] = [r for r in db.all("SELECT * FROM runs") if r["id"] in traces]
    out["steps"] = [s for s in db.all("SELECT * FROM steps ORDER BY id") if s["run_id"] in traces]
    return out


def load_snapshot(db: Database, path: Path = SNAPSHOT) -> int:
    """Fills an empty database with the saved runs. Returns how many runs were added."""
    if not path.is_file() or db.one("SELECT 1 FROM eval_runs"):
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    for table in TABLES:
        for row in data.get(table, []):
            db.insert(table, row)
    return len(data.get("eval_runs", []))
