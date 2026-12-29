"""Regression classification, gates and the command line."""

from __future__ import annotations

import copy
import json

import pytest
from typer.testing import CliRunner

from tests.conftest import ROOT
from traceeval.agents.config import ConfigError
from traceeval.cli import app
from traceeval.gate import ExitCode, GateConfig, evaluate_gate, load_gate_config
from traceeval.regression import Outcome, Tolerance, classify, compare_runs
from traceeval.storage import Store

LIMIT = Tolerance(warn=0.02, fail=0.05)


@pytest.mark.parametrize(
    ("worsening", "interval", "pairs", "outcome"),
    [
        (0.20, (0.10, 0.30), 20, Outcome.REGRESSION),
        (0.20, (-0.01, 0.40), 20, Outcome.INSUFFICIENT),
        (0.20, (0.10, 0.30), 3, Outcome.INSUFFICIENT),
        (0.20, None, 20, Outcome.INSUFFICIENT),
        (0.03, (0.01, 0.05), 20, Outcome.WARNING),
        (0.01, (0.00, 0.02), 20, Outcome.ACCEPTABLE),
        (-0.10, (-0.20, -0.05), 20, Outcome.IMPROVEMENT),
        (-0.10, (-0.20, 0.05), 20, Outcome.ACCEPTABLE),
    ],
)
def test_classification(worsening, interval, pairs, outcome):
    assert classify(worsening, interval, LIMIT, pairs, 8)[0] is outcome


def metric(comparison, name):
    return next(m for m in comparison.metrics if m.metric == name)


def test_introduced_regression_is_detected(runs):
    result = compare_runs(runs["support-baseline"], runs["support-candidate-regressed"])
    assert result.valid and result.overall is Outcome.REGRESSION
    assert metric(result, "tool_selection_accuracy").outcome is Outcome.REGRESSION
    assert result.success_test["lost"] == len(result.regressed_cases) == 10
    assert result.success_test["p_value"] < 0.01
    assert all(c["path"].startswith("tools.") for c in result.config_changes)


def test_small_drop_is_not_called_significant(runs):
    result = compare_runs(runs["knowledge-baseline"], runs["knowledge-candidate-regressed"])
    found = metric(result, "task_success_rate")
    assert found.outcome is Outcome.INSUFFICIENT and found.worsening == pytest.approx(2 / 12)


def test_missing_usage_is_not_treated_as_zero(runs):
    found = metric(compare_runs(runs["support-baseline"], runs["support-candidate-good"]), "input_tokens")
    assert found.outcome is Outcome.INSUFFICIENT and found.candidate is None


def test_invalid_comparisons(runs):
    base = runs["support-baseline"]
    for path, value, reason in (
        (("dataset", "hash"), "x", "dataset content"),
        (("dataset", "split"), "heldout", "split"),
        (("evaluators", "hash"), "x", "evaluators"),
        (("dataset", "case_ids"), ["a"], "different cases"),
    ):
        other = copy.deepcopy(base)
        getattr(other, path[0])[path[1]] = value
        result = compare_runs(base, other)
        assert not result.valid and result.overall is Outcome.INVALID and reason in " ".join(result.invalid_reasons)
    other = base.model_copy(update={"execution_kind": "llm"})
    assert "real model" in compare_runs(base, other).invalid_reasons[0]


def test_latency_is_not_compared_across_machines(runs):
    other = copy.deepcopy(runs["support-baseline"])
    other.environment["fingerprint"] = "another"
    result = compare_runs(runs["support-baseline"], other)
    assert result.valid and metric(result, "latency_p95_ms").outcome is Outcome.INVALID


def test_tiny_latency_changes_are_noise(runs):
    base, slow, slower = (copy.deepcopy(runs["support-baseline"]) for _ in range(3))
    for index, case in enumerate(base.cases):
        case.result.latency_ms = 4.0
        slow.cases[index].result.latency_ms = 7.0
        slower.cases[index].result.latency_ms = 54.0
    assert metric(compare_runs(base, slow), "latency_p50_ms").outcome is Outcome.ACCEPTABLE
    assert metric(compare_runs(base, slower), "latency_p50_ms").outcome is Outcome.REGRESSION


def test_latency_is_not_compared_when_waiting_dominates(runs):
    base = copy.deepcopy(runs["support-baseline"])
    for case in base.cases:
        case.result.latency_ms, case.result.model_compute_ms = 30_000, 600
    result = compare_runs(base, copy.deepcopy(base))
    found = metric(result, "latency_p50_ms")
    assert found.outcome is Outcome.INVALID and "waiting" in found.explanation
    assert metric(result, "model_compute_p50_ms").outcome is Outcome.ACCEPTABLE


@pytest.fixture
def gate() -> GateConfig:
    return load_gate_config(ROOT / "configs/gates/structured-output.yaml")


def test_gate_accepts_and_rejects(runs, gate):
    base = runs["support-baseline"]
    good = evaluate_gate(gate, runs["support-candidate-good"], base)
    bad = evaluate_gate(gate, runs["support-candidate-regressed"], base)
    assert (good.passed, good.exit_code) == (True, 0)
    assert (bad.passed, bad.exit_code) == (False, 1)


def test_gate_missing_evidence_never_passes(runs):
    config = GateConfig(
        name="g", version="1", criteria=[{"metric": "structured_output_validity", "type": "min", "value": 0}]
    )
    decision = evaluate_gate(config, runs["knowledge-baseline"])
    assert decision.exit_code == ExitCode.MISSING_EVIDENCE and decision.criteria[0].status == "missing"
    few = runs["support-baseline"].model_copy(update={"cases": runs["support-baseline"].cases[:3]})
    config = GateConfig(name="g", version="1", criteria=[{"metric": "task_success_rate", "type": "min", "value": 0}])
    assert evaluate_gate(config, few).exit_code == ExitCode.MISSING_EVIDENCE


def test_gate_ignores_edited_summaries(runs):
    forged = copy.deepcopy(runs["support-candidate-regressed"])
    forged.metrics["task_success_rate"].value = 1.0
    config = GateConfig(name="g", version="1", criteria=[{"metric": "task_success_rate", "type": "min", "value": 0.9}])
    assert evaluate_gate(config, forged).exit_code == ExitCode.FAILED


def test_gate_optional_criteria_only_warn(runs):
    config = GateConfig(
        name="g",
        version="1",
        criteria=[
            {"metric": "error_rate", "type": "max", "value": 0},
            {"metric": "task_success_rate", "type": "min", "value": 1.0, "required": False},
        ],
    )
    decision = evaluate_gate(config, runs["support-candidate-regressed"])
    assert decision.passed and decision.criteria[1].status == "warn"


def test_gate_config_validation(tmp_path):
    path = tmp_path / "g.yaml"
    path.write_text("name: g\nversion: '1'\ncriteria: [{metric: nothing, type: max_regression, value: 1}]")
    with pytest.raises(ConfigError, match="not supported"):
        load_gate_config(path)


# Command line -----------------------------------------------------------------
cli = CliRunner()


@pytest.fixture
def files(tmp_path, runs, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("TRACEEVAL_DB", str(tmp_path / "t.db"))
    for name, run in runs.items():
        (tmp_path / f"{name}.json").write_text(run.model_dump_json(), encoding="utf-8")
    return tmp_path


def test_cli_run_stores_traces(files):
    output = files / "out.json"
    result = cli.invoke(app, ["run", "-a", "configs/agents/support-baseline.yaml", "--limit", "2", "-o", str(output)])
    assert result.exit_code == 0, result.output
    run = json.loads(output.read_text(encoding="utf-8"))
    store = Store(files / "t.db")
    listed = store.list_traces(run_id=run["run_id"])
    assert listed["total"] == 2
    trace = store.get_trace(run["cases"][0]["result"]["trace_id"])
    assert {"case", "agent", "model", "tool", "evaluation"} <= {s["category"] for s in trace["spans"]}
    store.close()
    assert cli.invoke(app, ["traces", "export", str(files / "t.jsonl"), "--run-id", run["run_id"]]).exit_code == 0
    assert len((files / "t.jsonl").read_text(encoding="utf-8").splitlines()) == 2
    assert "Deleted" in cli.invoke(app, ["traces", "purge", "--older-than-days", "0"]).output


def test_cli_gate_exit_codes(files):
    summary = files / "summary.md"
    base = ["-b", str(files / "support-baseline.json"), "-c", "configs/gates/structured-output.yaml"]
    good = cli.invoke(app, ["gate", str(files / "support-candidate-good.json"), *base, "--summary", str(summary)])
    bad = cli.invoke(app, ["gate", str(files / "support-candidate-regressed.json"), *base, "--summary", str(summary)])
    assert (good.exit_code, bad.exit_code) == (0, 1)
    assert "PASSED" in summary.read_text(encoding="utf-8") and "FAILED" in summary.read_text(encoding="utf-8")
    assert cli.invoke(app, ["gate", str(files / "gone.json"), *base]).exit_code == 3
    (files / "broken.json").write_text("{}")
    assert cli.invoke(app, ["gate", str(files / "broken.json"), *base]).exit_code == 3
    assert cli.invoke(app, ["gate", str(files / "knowledge-baseline.json"), *base]).exit_code == 4
    assert cli.invoke(app, ["gate", str(files / "support-baseline.json"), "-c", base[3]]).exit_code == 3
    assert cli.invoke(app, ["gate", str(files / "support-baseline.json"), "-c", "nope.yaml"]).exit_code == 2


def test_cli_compare_report_evaluate_import(files):
    args = [str(files / "support-baseline.json"), str(files / "support-candidate-regressed.json")]
    assert cli.invoke(app, ["compare", *args, "-o", str(files / "c.json")]).exit_code == 0
    assert cli.invoke(app, ["compare", *args, "-o", str(files / "c.md")]).exit_code == 0
    assert "Cases that got worse" in (files / "c.md").read_text(encoding="utf-8")
    assert cli.invoke(app, ["compare", args[0], str(files / "knowledge-baseline.json")]).exit_code == 4
    assert cli.invoke(app, ["report", args[1], "-o", str(files / "r.md")]).exit_code == 0
    assert "deterministic fixture" in (files / "r.md").read_text(encoding="utf-8")
    assert cli.invoke(app, ["evaluate", args[0], "-o", str(files / "again.json")]).exit_code == 0
    assert cli.invoke(app, ["import", args[0], str(files / "c.json")]).exit_code == 0


def test_cli_usage_errors(files):
    agent = ["run", "-a", "configs/agents/support-baseline.yaml"]
    assert cli.invoke(app, [*agent, "--split", "heldout"]).exit_code == 2
    assert cli.invoke(app, [*agent, "--split", "wrong"]).exit_code == 2
    assert cli.invoke(app, [*agent, "--evaluator", "nope"]).exit_code == 2
    assert cli.invoke(app, ["serve", "--host", "0.0.0.0"]).exit_code == 2
    assert cli.invoke(app, ["dataset", "validate"]).exit_code == 0
    assert "1.0.0" in cli.invoke(app, ["--version"]).output
