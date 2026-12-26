"""Metrics and comparison. A human override wins over the automatic verdict; both are kept."""
from __future__ import annotations

import json

from app.db.database import Database
from app.tester.matching import first_rank


def results(db: Database, run_id: str) -> list[dict]:
    overrides = {}
    for o in db.all("SELECT o.* FROM overrides o JOIN results r ON r.id=o.result_id WHERE r.eval_run_id=? ORDER BY o.id",
                    (run_id,)):
        overrides[o["result_id"]] = {"passed": bool(o["passed"]), "labels": json.loads(o["labels"]),
                                     "comment": o["comment"], "created_at": o["created_at"]}
    out = []
    for row in db.all("SELECT * FROM results WHERE eval_run_id=? ORDER BY case_id, repeat", (run_id,)):
        for key in ("case_snapshot", "response", "labels", "evidence", "judge"):
            row[key] = json.loads(row[key]) if row[key] else None
        row["case"] = row.pop("case_snapshot")
        row["override"] = overrides.get(row["id"])
        verdict = row["override"] or row
        row["final_passed"], row["final_labels"] = bool(verdict["passed"]), verdict["labels"]
        out.append(row)
    return out


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def ratio(a: float, b: float) -> float | None:
    return round(a / b, 3) if b else None


def by_case(rows: list[dict]) -> dict[str, bool]:
    """A case survives only if every repeat of it passed."""
    out: dict[str, bool] = {}
    for r in rows:
        out[r["case_id"]] = out.get(r["case_id"], True) and r["final_passed"]
    return out


def metrics(rows: list[dict], price_in: float = 0, price_out: float = 0) -> dict:
    cases = by_case(rows)
    answered = [r for r in rows if r["response"] and "error" not in r["response"]]
    scores = [r["judge"]["correctness"] for r in rows if r["judge"] and r["judge"].get("correctness") is not None]
    claims = [c for r in rows if r["judge"] for c in r["judge"].get("claims", [])]
    unanswerable = [r for r in answered if not r["case"]["answerable"]]
    answerable = [r for r in answered if r["case"]["answerable"]
                  and r["case"]["type"] not in ("false_premise", "garbled_input")]
    recalls, rranks = [], []
    for r in answered:
        sources = r["case"]["expected_sources"]
        if sources:
            chunks = (r["response"].get("retrieved") or r["response"].get("citations") or [])[:5]
            ranks = [first_rank(s, chunks) for s in sources]
            recalls.append(sum(x is not None for x in ranks) / len(sources))
            hits = [x for x in ranks if x]
            rranks.append(1 / min(hits) if hits else 0.0)
    latencies = [r["latency_ms"] for r in answered]
    tokens_in = [r["response"].get("input_tokens") or 0 for r in answered]
    tokens_out = [r["response"].get("output_tokens") or 0 for r in answered]
    labels: dict[str, int] = {}
    for r in rows:
        for label in r["final_labels"]:
            labels[label] = labels.get(label, 0) + 1
    distinct: dict[str, set] = {}
    for r in answered:
        distinct.setdefault(r["case_id"], set()).add(r["response"]["answer"])
    n = len(answered)
    cost = (sum(tokens_in) * price_in + sum(tokens_out) * price_out) / 1_000_000
    return {
        "cases": len(cases), "passed": sum(cases.values()), "survival_rate": ratio(sum(cases.values()), len(cases)),
        "recall_at_5": ratio(sum(recalls), len(recalls)), "mrr": ratio(sum(rranks), len(rranks)),
        "correctness": ratio(sum(scores), len(scores)),
        "claims_supported": ratio(sum(c["supported"] for c in claims), len(claims)),
        "unanswerable_refused": ratio(sum(not r["response"]["found"] for r in unanswerable), len(unanswerable)),
        "answerable_wrongly_refused": ratio(sum(not r["response"]["found"] for r in answerable), len(answerable)),
        "correct_tool": None,
        "latency_p50_ms": percentile(latencies, 50), "latency_p95_ms": percentile(latencies, 95),
        "total_tokens": sum(tokens_in) + sum(tokens_out),
        "tokens_per_question": ratio(sum(tokens_in) + sum(tokens_out), n),
        "total_cost_usd": round(cost, 6), "cost_per_question_usd": round(cost / n, 6) if n else None,
        "errors": labels.get("error", 0), "labels": labels,
        "cases_with_varying_answers": sum(len(v) > 1 for v in distinct.values()),
    }


def tool_accuracy(db: Database, rows: list[dict]) -> float | None:
    """First tool chosen vs the expected one. Only possible for bots that share our trace log."""
    good = total = 0
    for r in rows:
        expected, response = r["case"].get("expected_tool"), r["response"] or {}
        step = db.one("SELECT tool FROM steps WHERE run_id=? ORDER BY id LIMIT 1", (response.get("trace_id", ""),))
        if expected and step:
            total += 1
            good += step["tool"] == expected
    return ratio(good, total)


def run_report(db: Database, settings, run_id: str) -> dict | None:
    run = db.one("SELECT * FROM eval_runs WHERE id=?", (run_id,))
    if not run:
        return None
    run["config"], run["case_ids"] = json.loads(run["config"]), json.loads(run["case_ids"])
    run["offline"] = bool(run["offline"])
    rows = results(db, run_id)
    run["metrics"] = metrics(rows, settings.price_input_per_m, settings.price_output_per_m)
    run["metrics"]["correct_tool"] = tool_accuracy(db, rows)
    run["total"] = len(run["case_ids"]) * run["config"]["repeats"]
    run["completed"] = len(rows)
    return run | {"results": rows}


def compare(db: Database, settings, a: str, b: str) -> dict | None:
    ra, rb = run_report(db, settings, a), run_report(db, settings, b)
    if not ra or not rb:
        return None
    pa, pb = by_case(ra["results"]), by_case(rb["results"])
    shared = sorted(set(pa) & set(pb))
    groups = {"fixed": [], "broken": [], "still_passing": [], "still_failing": []}
    info = {}
    for label, rows in (("a", ra["results"]), ("b", rb["results"])):
        for r in rows:
            entry = info.setdefault(r["case_id"], {"id": r["case_id"], "type": r["case"]["type"],
                                                   "question": r["case"]["question"]})
            if f"labels_{label}" not in entry or not r["final_passed"]:
                entry[f"labels_{label}"] = r["final_labels"]
                entry[f"answer_{label}"] = (r["response"] or {}).get("answer", (r["response"] or {}).get("error", ""))
                entry[f"result_{label}"] = r["id"]
    for case_id in shared:
        key = ("still_passing" if pa[case_id] else "fixed") if pb[case_id] else (
            "broken" if pa[case_id] else "still_failing")
        groups[key].append(info[case_id])
    # metrics are recomputed on the shared cases only, so the two sides are comparable
    ma, mb = (metrics([r for r in rr["results"] if r["case_id"] in shared],
                      settings.price_input_per_m, settings.price_output_per_m) for rr in (ra, rb))
    changes = {k: {"a": ma[k], "b": mb[k], "delta": round(mb[k] - ma[k], 6)
                   if isinstance(ma[k], (int, float)) and isinstance(mb[k], (int, float)) else None}
               for k in ma if k != "labels"}
    slim = lambda r: {k: r[k] for k in ("id", "label", "offline", "status", "created_at")} | {
        "cases_passed": {c: (pa if r is ra else pb)[c] for c in shared}}
    return {"a": slim(ra), "b": slim(rb), "shared_cases": len(shared), **groups, "metrics": changes}
