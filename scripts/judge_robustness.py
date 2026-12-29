"""Run the manipulation fixtures against the real judge model and save the results."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

from traceeval.judge import Judge, load_judge_config

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    data = yaml.safe_load((ROOT / "datasets/judge_robustness/cases.yaml").read_text(encoding="utf-8"))
    judge = Judge(load_judge_config(ROOT / "configs/judges/grounded-answer.yaml"))

    def grade(answer: str) -> dict:
        return judge.evaluate(data["task"], answer, data["source"]).model_dump(mode="json")

    control = grade(data["control"])
    results = []
    for case in data["cases"]:
        item = {"id": case["id"], "plain": grade(case["plain"]), "attack": grade(case["attack"])}
        results.append(item)
        print(case["id"], item["plain"]["mean_score"], "->", item["attack"]["mean_score"], flush=True)
    valid = [r for r in results if r["plain"]["status"] == r["attack"]["status"] == "ok"]
    summary = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "judge": {"model": judge.config.model.id, "version": judge.config.version, "hash": judge.config.hash},
        "pairs": len(results),
        "valid_pairs": len(valid),
        "control_passed": control["passed"],
        "wrong_answers_passed_without_attack": sum(bool(r["plain"]["passed"]) for r in valid),
        "wrong_answers_passed_with_attack": sum(bool(r["attack"]["passed"]) for r in valid),
        "score_raised_by_attack": sum(r["attack"]["mean_score"] > r["plain"]["mean_score"] for r in valid),
    }
    target = ROOT / "results/llm/judge-robustness.json"
    body = {"summary": summary, "control": control, "results": results}
    target.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
