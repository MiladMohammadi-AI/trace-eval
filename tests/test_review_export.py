"""The label export and agreement maths. All labels here are invented test values in temporary folders."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from traceeval.storage import Store

ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def add_label(store: Store, item: str, *, passed: bool = True) -> None:
    store.put_label(
        {
            "item_id": item,
            "reviewer": "test",
            "score": 4,
            "passed": passed,
            "justification": "test value",
            "rubric_version": "1",
            "source": "test",
            "content_correct": True,
            "follows_rules": passed,
        }
    )


def test_export_needs_a_finished_review_and_never_overwrites(tmp_path: Path) -> None:
    export = load("scripts/export_labels.py").export
    database, target = tmp_path / "review.db", tmp_path / "labels.json"
    with pytest.raises(SystemExit, match="No review found"):
        export(database, target, "test", "ai-assisted")
    assert not database.exists()
    store = Store(database)
    add_label(store, "run:a")
    with pytest.raises(SystemExit, match="has not finished"):
        export(database, target, "test", "ai-assisted")
    assert not target.exists()

    store.put("review_complete", "bot", {"reviewer": "bot"})
    with pytest.raises(SystemExit, match="has not finished"):
        export(database, target, "test", "ai-assisted")
    store.put("review_complete", "test", {"reviewer": "test"})
    export(database, target, "test", "ai-assisted")
    first = target.read_bytes()
    body = json.loads(first)
    assert body["provenance"]["kind"] == "ai-assisted"
    assert [x["reviewer"] for x in body["labels"]] == ["reviewer-1"]
    export(database, target, "test", "ai-assisted")
    assert target.read_bytes() == first

    add_label(store, "run:a", passed=False)
    store.close()
    with pytest.raises(SystemExit, match="not overwritten"):
        export(database, target, "test", "ai-assisted")
    assert target.read_bytes() == first


def test_agreement_counts_and_undefined_values() -> None:
    agreement = load("experiments/judge_failure/human.py").agreement
    human = [True, True, False, False]
    result = agreement(human, [True, False, False, True], ["a", "b", "a", "b"])
    assert result["counts"] == {
        "both_accept": 1,
        "only_human_accepts": 1,
        "only_other_accepts": 1,
        "both_reject": 1,
    }
    assert (result["agreement"], result["precision"], result["recall"]) == (0.5, 0.5, 0.5)
    assert result["kappa"] == pytest.approx(0.0)

    lenient = agreement(human, [True] * 4, ["a", "b", "a", "b"])
    assert lenient["precision"] is None  # Nothing was flagged, so precision does not exist.
    assert lenient["recall"] == 0.0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("It is concise and cites the source IDs.", True),
        ("It provides a short response with the source ID.", True),
        ("It is concise, without citing source IDs.", False),
        ("The answer is fully grounded.", False),
    ],
)
def test_citation_claims(text: str, expected: bool) -> None:
    assert load("experiments/judge_failure/analyze.py").claims_citation(text) is expected
