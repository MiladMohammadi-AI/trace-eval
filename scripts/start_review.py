"""Open the labelling page for the 24 prepared answers.

Usage: python scripts/start_review.py [PORT]     then open the printed address.
Labels are kept in data/review-human.db. No other script writes to or deletes that file.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from typer.main import get_command

from traceeval.cli import app
from traceeval.storage import Store

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "review-human.db"


def main() -> None:
    os.chdir(ROOT)
    port = sys.argv[1] if len(sys.argv) > 1 else "8321"
    os.environ["TRACEEVAL_DB"] = str(DATABASE)
    store = Store(DATABASE)
    ready = bool(store.documents("run"))
    store.close()
    if not ready:
        files = [str(ROOT / f"results/llm/knowledge-{v}-calibration.json") for v in ("baseline", "candidate")]
        get_command(app).main(["import", *files], standalone_mode=False)
    print(
        f"\nLabel the answers here: http://127.0.0.1:{port}/annotate\nPress Ctrl+C to stop. Your labels are saved.\n",
        flush=True,
    )
    get_command(app).main(["serve", "--port", port])


if __name__ == "__main__":
    main()
