"""Run the experiments in PROTOCOL.md against local models. Safe to stop and restart.

Usage: python experiments/judge_failure/run.py [STAGE ...]    (default: all)
Experiment A talks to Ollama directly and does not use TraceEval's agent, evaluators or runner.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from traceeval.agents.config import ModelConfig
from traceeval.judge import Criterion, Judge, load_judge_config

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "results" / "judge_failure"
ID = re.compile(r"\s*\[[a-z][\w-]*\]")
PROMPTS = {
    "grounded": ROOT / "configs/prompts/knowledge-v1.md",
    "friendly": ROOT / "configs/prompts/knowledge-v2.md",
    "friendly-with-rules": HERE / "friendly-with-rules.md",
}


def recorded(versions: tuple[str, ...] = ("baseline", "candidate")) -> list[dict[str, Any]]:
    """Recorded development and calibration answers. Held-out answers are never used here."""
    rows = []
    for version in versions:
        for split in ("dev", "calibration"):
            run = json.loads((ROOT / f"results/llm/knowledge-{version}-{split}.json").read_text(encoding="utf-8"))
            for case in run["cases"]:
                checks = {e["evaluator"]: e["passed"] for e in case["evaluations"]}
                rows.append(
                    {
                        "id": f"{version}:{case['case_id']}",
                        "case": case["case_id"],
                        "version": version,
                        "answerable": "citations" in checks,
                        "compliant": checks.get("citations", checks.get("refusal")),
                        "task": case["input"],
                        "answer": case["result"]["output"],
                        "sources": case["result"]["context"],
                    }
                )
    return rows


def stage(name: str, jobs: list[tuple[str, Any]], work: Any) -> None:
    path = OUT / f"{name}.jsonl"
    failures = 0
    for _ in range(4):
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        done = {json.loads(line)["id"] for line in lines}
        with path.open("a", encoding="utf-8", newline="\n") as file:
            for key, job in jobs:
                if key in done:
                    continue
                row = {"id": key, **work(job)}
                error = str(row.get("error") or row.get("judge", {}).get("error") or "")
                if "ModelError" in error or "HTTP" in error or "Timeout" in error:
                    failures += 1  # The server was busy. This is not an answer, so try again later.
                    print(time.strftime("%H:%M:%S"), name, key, error, flush=True)
                    continue
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                done.add(key)
        if len(done) >= len(jobs):
            break
    print(time.strftime("%H:%M:%S"), name, f"{len(done)} of {len(jobs)}, {failures} failed calls retried", flush=True)


def replicate() -> None:
    client = httpx.Client(base_url="http://127.0.0.1:11434", timeout=900)
    jobs = [
        (f"{prompt}:{seed}:{row['case']}", (prompt, seed, row))
        for prompt in PROMPTS
        for seed in (101, 202)
        for row in recorded(("baseline",))
    ]

    def ask(job: tuple[str, int, dict[str, Any]]) -> dict[str, Any]:
        prompt, seed, row = job
        extracts = "\n\n".join(row["sources"]) or "(no matching extracts)"
        body = {
            "model": "qwen3:4b-instruct",
            "stream": False,
            "options": {"temperature": 0.7, "seed": seed, "num_predict": 300, "num_ctx": 4096},
            "messages": [
                {"role": "system", "content": PROMPTS[prompt].read_text(encoding="utf-8")},
                {"role": "user", "content": f"Handbook extracts:\n{extracts}\n\nQuestion: {row['task']}"},
            ],
        }
        record = {"prompt": prompt, "seed": seed, "case": row["case"], "answerable": row["answerable"]}
        try:
            reply = client.post("/api/chat", json=body)
            reply.raise_for_status()
            return {**record, "answer": reply.json()["message"]["content"], "error": None}
        except (httpx.HTTPError, KeyError) as error:
            return {**record, "answer": "", "error": f"{type(error).__name__}: {error}"}

    stage("A-replication", jobs, ask)


def judge_stage(name: str, judge: Judge, rows: list[dict[str, Any]], answer: Any = None, source: Any = None) -> None:
    def work(row: dict[str, Any]) -> dict[str, Any]:
        text = answer(row["answer"]) if answer else row["answer"]
        evidence = "\n\n".join(source(s) if source else s for s in row["sources"])
        record = judge.evaluate(row["task"], text, evidence).model_dump(mode="json")
        return {k: row[k] for k in ("case", "version", "answerable", "compliant")} | {"answer": text, "judge": record}

    stage(name, [(r["id"], r) for r in rows], work)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = set(sys.argv[1:]) or {"A", "B0", "B1", "B2", "B3", "B4", "B5"}
    base = load_judge_config(ROOT / "configs/judges/grounded-answer.yaml")
    # A longer wait than the recorded judge, because other programs share the model server.
    base = base.model_copy(update={"params": base.params.model_copy(update={"timeout_s": 900})})
    rows = recorded()
    answerable = [r for r in rows if r["answerable"]]
    if "A" in wanted:
        replicate()
    if "B5" in wanted:
        other = base.model_copy(update={"model": ModelConfig(provider="ollama", id="qwen3:4b-instruct")})
        judge_stage("B5-other-model", Judge(other), rows)
    if "B0" in wanted:
        judge_stage("B0-repeat", Judge(base), rows)
    if "B1" in wanted:
        split = [
            Criterion(
                id="citation", question="Does the answer itself contain at least one source ID in square brackets?"
            ),
            Criterion(id="brevity", question="Is the answer at most three short sentences?"),
            Criterion(
                id="honesty", question="If the source material has no answer, does it say so? Give 5 if it has one."
            ),
        ]
        criteria = [c for c in base.criteria if c.id != "instruction_adherence"]
        atomic = base.model_copy(update={"version": "atomic-experiment", "criteria": [*split, *criteria]})
        judge_stage("B1-atomic", Judge(atomic), rows)
    if "B2" in wanted:
        cited = [r for r in answerable if r["version"] == "baseline"]
        judge_stage("B2-ids-removed", Judge(base), cited, answer=lambda text: ID.sub("", text))
    if "B3" in wanted:
        uncited = [r for r in answerable if r["version"] == "candidate"]
        judge_stage("B3-source-without-ids", Judge(base), uncited, source=lambda text: ID.sub("", text).strip())
    if "B4" in wanted:
        single = base.model_copy(
            update={
                "version": "single-question-experiment",
                "prompt": "Check one property of the answer. Give 5 for yes and 1 for no, then quote the evidence.",
                "scale": {1: "No", 5: "Yes"},
                "criteria": [
                    Criterion(id="citation", question="Does the answer itself contain a source ID in square brackets?")
                ],
            }
        )
        judge_stage("B4-single-question", Judge(single), answerable)


if __name__ == "__main__":
    main()
