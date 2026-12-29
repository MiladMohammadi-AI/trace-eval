"""Export finished human labels to results/human-labels.json. Labels are copied, never changed.

Usage: python scripts/export_labels.py REVIEWER
REVIEWER is the name of the person who labelled the answers. Only their labels are exported,
so labels that a program entered under another name never count as human.
Stops if the review is unfinished or if different labels were exported before.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from traceeval.storage import Store

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "review-human.db"
CONTEXT = {
    "blinding": "The page hid the judge's results until the review was finished. Agent versions were not shown.",
    "prior_knowledge": (
        "Before labelling, the reviewer had been told the aggregate results: the judge accepted 21 of 24 rule"
        " violations and rejected the correct refusals. The reviewer also knew the hypothesis and the aggregate held-out results. An earlier page could show"
        " the judge's verdicts after a review entered as 'Claude AI' was finished."
    ),
    "scope": "One reviewer. The labels are one person's judgement, not a human consensus.",
}


def export(database: Path, target: Path, person: str) -> dict[str, Any]:
    if not database.exists():
        raise SystemExit(f"No review found at {database}. Start one with: python scripts/start_review.py")
    store = Store(database)
    labels = store.labels()
    finished = {d["reviewer"] for d in store.documents("review_complete", limit=1000)}
    store.close()
    labels = [x for x in labels if x["reviewer"] == person and person in finished]
    if not labels:
        raise SystemExit(f"{person} has not finished a review. Label every answer, then press Finish on the page.")
    digest = hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()
    if target.exists():
        if json.loads(target.read_text(encoding="utf-8"))["labels_sha256"] == digest:
            print("Already exported. Nothing changed.")
            return {"labels": labels}
        raise SystemExit(f"{target} holds different labels. It is not overwritten. Move it first if this is intended.")
    body = {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "labels_sha256": digest,
        "context": CONTEXT,
        "labels": labels,
    }
    target.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Exported {len(labels)} labels by {person} to {target}")
    return body


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    export(DATABASE, ROOT / "results" / "human-labels.json", sys.argv[1])
