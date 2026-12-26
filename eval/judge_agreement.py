"""How often does the judge agree with you?
  python -m eval.judge_agreement export eval/results/<run>.json   writes eval/human_labels.csv (15 answers)
  fill the human_score column with 0, 0.5 or 1, then:
  python -m eval.judge_agreement score"""
import csv
import json
import random
import sys
from pathlib import Path

SHEET = Path(__file__).parent / "human_labels.csv"
FIELDS = ["case_id", "question", "expected", "answer", "human_score", "judge_score"]


def export(run_file: str) -> None:
    report = json.loads(Path(run_file).read_text())
    if report["offline"]:
        sys.exit("This run used the offline heuristic, not a judge model. Run with LLM_MODE=real first.")
    if SHEET.exists():
        sys.exit(f"{SHEET} already exists; move it away so your labels are not overwritten.")
    rows = [r for r in report["results"] if r["judge"] and r["judge"]["judge"] not in ("code", "heuristic")]
    if len(rows) < 15:
        print(f"Only {len(rows)} model-judged answers in this run; add more with --split all.")
    with SHEET.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for r in random.Random(1).sample(rows, min(15, len(rows))):
            w.writerow({"case_id": r["case_id"], "question": r["case"]["question"],
                        "expected": r["case"]["expected_answer"], "answer": r["response"]["answer"],
                        "human_score": "", "judge_score": r["judge"]["correctness"]})
    print(f"Wrote {SHEET}. Hide the judge_score column while you label.")


def score() -> None:
    with SHEET.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["human_score"].strip()]
    if not rows:
        sys.exit("No human_score values filled in yet.")
    same = sum(float(r["human_score"]) == float(r["judge_score"]) for r in rows)
    print(f"Judge agrees with you on {same}/{len(rows)} answers ({same / len(rows):.0%}).")


if __name__ == "__main__":
    export(sys.argv[2]) if sys.argv[1:2] == ["export"] else score()
