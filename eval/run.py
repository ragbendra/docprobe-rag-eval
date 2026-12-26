"""python -m eval.run            one baseline run, writes eval/results/<timestamp>.json and .md
python -m eval.run --retrieval-only   recall@5 and MRR across retrieval settings (no LLM needed)"""
from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import httpx

from app.api.main import create_app
from app.config import Settings, load_dotenv
from app.services import Services
from app.tester.cases import ROOT, list_cases, load_dataset, read_dataset
from app.tester.matching import first_rank
from app.tester.report import run_report
from app.tester.runner import create_run, execute

RESULTS = ROOT / "eval" / "results"
TARGETS = {"recall_at_5": ">= 0.85", "correctness": ">= 0.80", "claims_supported": ">= 0.90",
           "unanswerable_refused": ">= 0.85", "answerable_wrongly_refused": "<= 0.10", "correct_tool": ">= 0.90"}


def build(settings: Settings) -> Services:
    services = Services(settings)
    for path in sorted((ROOT / "docs").glob("pep-*")):
        services.documents.ingest(path.name, path.read_bytes())
    load_dataset(services.db)
    return services


def retrieval_scores(services: Services, split: str, mode: str) -> dict:
    recalls, rranks, misses = [], [], []
    for case in read_dataset():
        if not case["expected_sources"] or split not in (case["split"], "all"):
            continue
        hits = services.store.search(case["question"], 5, mode)
        chunks = [{"filename": c.filename, "text": c.text} for c, _ in hits]
        ranks = [first_rank(s, chunks) for s in case["expected_sources"]]
        recalls.append(sum(r is not None for r in ranks) / len(ranks))
        found = [r for r in ranks if r]
        rranks.append(1 / min(found) if found else 0.0)
        if len(found) < len(ranks):
            misses.append(case["id"])
    return {"cases": len(recalls), "recall_at_5": round(sum(recalls) / len(recalls), 3),
            "mrr": round(sum(rranks) / len(rranks), 3), "misses": misses}


def retrieval_experiments(base: Settings, split: str) -> None:
    modes = ["bm25"] if base.embedder == "hash" else ["vector", "bm25", "hybrid"]
    rows = []
    for size in (400, 800, 1200):
        with tempfile.TemporaryDirectory() as tmp:
            services = build(replace(base, data_dir=tmp, chunk_size=size))
            for mode in modes:
                rows.append({"chunk_size": size, "mode": mode, **retrieval_scores(services, split, mode)})
    RESULTS.mkdir(parents=True, exist_ok=True)
    name = f"retrieval_{split}_{base.embedder.replace('-', '_')}"
    (RESULTS / f"{name}.json").write_text(json.dumps(rows, indent=2) + "\n")
    lines = [f"# Retrieval on the {split} set (embedder: {base.embedder})", "",
             "| Chunk size | Mode | Cases | recall@5 | MRR | Cases with a missed passage |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['chunk_size']} | {r['mode']} | {r['cases']} | {r['recall_at_5']} | {r['mrr']} | "
              f"{', '.join(r['misses']) or 'none'} |" for r in rows]
    (RESULTS / f"{name}.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def markdown(report: dict, settings: Settings) -> str:
    lines = [f"# {report['label']} ({report['id']})", ""]
    if report["offline"]:
        lines += ["> **Offline stand-in model and heuristic judge. These are pipeline checks, not results.**", ""]
    lines += [f"model: {settings.model_name} · embedder: {settings.embedder} · retrieval: {settings.retrieval_mode}"
              f" · prompt: {settings.prompt_version} · chunk size: {settings.chunk_size}", "",
              "| Metric | Value | Target |", "|---|---|---|"]
    lines += [f"| {k} | {'n/a' if v is None else v} | {TARGETS.get(k, 'report')} |"
              for k, v in report["metrics"].items() if k != "labels"]
    lines += ["", "| Failure label | Count |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in sorted(report["metrics"]["labels"].items())] or ["| none | 0 |"]
    lines += ["", "## Failed cases", ""]
    lines += [f"- {r['case_id']} {', '.join(r['final_labels']) or 'wrong answer'}: {r['case']['question']}"
              for r in report["results"] if not r["final_passed"]] or ["none"]
    return "\n".join(lines) + "\n"


async def evaluate(settings: Settings, split: str, url: str | None, repeats: int, concurrency: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        services = build(replace(settings, data_dir=tmp)) if not url else Services(replace(settings, data_dir=tmp))
        if url:
            load_dataset(services.db)
        transport = None
        if not url:
            app = create_app(services=services)
            app.state.services = services  # ASGITransport does not run the lifespan hook
            transport, url = httpx.ASGITransport(app=app), "http://bot/ask"
        ids = [c["id"] for c in list_cases(services.db, "approved") if split in (c["split"], "all")]
        run_id = create_run(services.db, services.llm, label=f"{settings.retrieval_mode}-{settings.prompt_version}",
                            target_url=url, case_ids=ids, config={"repeats": repeats, "concurrency": concurrency})
        await execute(services.db, services.llm, run_id, transport=transport)
        return run_report(services.db, settings, run_id)


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    p.add_argument("--retrieval", choices=["vector", "bm25", "hybrid"])
    p.add_argument("--prompt", choices=["v1", "v2"])
    p.add_argument("--chunk-size", type=int)
    p.add_argument("--model")
    p.add_argument("--url", help="test an external bot instead of the built-in one")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--concurrency", type=int, default=1)
    p.add_argument("--retrieval-only", action="store_true")
    a = p.parse_args()
    overrides = {k: v for k, v in {"retrieval_mode": a.retrieval, "prompt_version": a.prompt,
                                   "chunk_size": a.chunk_size, "llm_model": a.model}.items() if v}
    settings = replace(Settings(), **overrides)
    if a.retrieval_only:
        return retrieval_experiments(settings, a.split)
    report = asyncio.run(evaluate(settings, a.split, a.url, a.repeats, a.concurrency))
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (RESULTS / f"{stamp}.json").write_text(json.dumps(report, indent=2))
    text = markdown(report, settings)
    (RESULTS / f"{stamp}.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
