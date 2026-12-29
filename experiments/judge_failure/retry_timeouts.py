"""Judge recorded answers again if the judge call failed because the model server was busy.

Usage: python experiments/judge_failure/retry_timeouts.py RUN_JSON...
Valid judgements, including invalid model output, are never repeated.
"""

from __future__ import annotations

import sys
from pathlib import Path

from traceeval.judge import Judge, load_judge_config
from traceeval.runner import RunRecord, compute_metrics

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    config = load_judge_config(ROOT / "configs/judges/grounded-answer.yaml")
    hash_before = config.hash
    config = config.model_copy(update={"params": config.params.model_copy(update={"timeout_s": 900})})
    judge = Judge(config)
    for name in sys.argv[1:]:
        path = Path(name)
        run = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
        retried = []
        for case in run.cases:
            if case.judge and case.judge.status == "error" and "ModelError" in (case.judge.error or ""):
                case.judge = judge.evaluate(case.input, case.result.output, "\n\n".join(case.result.context))
                case.judge.judge_hash = hash_before  # Only the waiting time differs.
                retried.append(case.case_id)
        run.metrics = compute_metrics(run.cases)
        path.write_text(run.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
        print(path.name, "retried:", ", ".join(retried) or "none", flush=True)


if __name__ == "__main__":
    main()
