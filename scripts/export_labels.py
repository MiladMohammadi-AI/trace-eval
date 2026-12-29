"""Export a finished review for publication. Labels are copied, never changed.

Usage: python scripts/export_labels.py REVIEWER {independent|ai-assisted}
Say "ai-assisted" if an AI assistant helped with any label and the affected ones are not known.
Independent labels go to results/human-labels.json, all others to results/ai-assisted-labels.json.
The reviewer's name is replaced by "reviewer-1". The original stays in data/, which Git ignores.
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
PROVENANCE = {
    "independent": "Labels made by one person without an AI assistant, by their own statement.",
    "ai-assisted": (
        "AI-assisted human annotation. The reviewer used an AI assistant (ChatGPT) for some labels and it is not"
        " recorded which. The whole set is therefore not independent human evaluation."
    ),
}
CONTEXT = {
    "blinding": "The page hid the judge's results until the review was finished. Agent versions were not shown.",
    "prior_knowledge": (
        "The reviewer maintains the project and knew the rules, the hypothesis and the aggregate results. An earlier"
        " page could show the judge's verdicts after a first review, entered under an AI assistant's name, was finished."
    ),
    "scope": "One reviewer. Not a human consensus.",
    "identity": "The reviewer's name was replaced. No other field was changed.",
}


def export(database: Path, target: Path, person: str, provenance: str) -> dict[str, Any]:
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
        "provenance": {"kind": provenance, "note": PROVENANCE[provenance]},
        "context": CONTEXT,
        "labels": [{**x, "reviewer": "reviewer-1"} for x in labels],
    }
    target.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Exported {len(labels)} {provenance} labels to {target}")
    return body


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in PROVENANCE:
        raise SystemExit(__doc__)
    name = "human-labels" if sys.argv[2] == "independent" else "ai-assisted-labels"
    export(DATABASE, ROOT / "results" / f"{name}.json", sys.argv[1], sys.argv[2])
