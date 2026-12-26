"""Saves your latest finished test runs as the sample shown by the public demo.

    python scripts/demo_snapshot.py          # the two newest finished runs
    python scripts/demo_snapshot.py R-AB12CD R-EF34AB
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings, load_dotenv  # noqa: E402
from app.db.database import Database  # noqa: E402
from app.demo import SNAPSHOT, export_snapshot  # noqa: E402


def main() -> None:
    load_dotenv()
    db = Database(Path(Settings().data_dir) / "docprobe.db")
    ids = sys.argv[1:] or [r["id"] for r in db.all(
        "SELECT id FROM eval_runs WHERE status='done' ORDER BY created_at DESC, rowid DESC LIMIT 2")]
    if not ids:
        sys.exit("No finished runs found. Start a run in the UI first.")
    data = export_snapshot(db, ids)
    SNAPSHOT.parent.mkdir(exist_ok=True)
    SNAPSHOT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {SNAPSHOT}: {len(data['eval_runs'])} runs, {len(data['results'])} results.")


if __name__ == "__main__":
    main()
