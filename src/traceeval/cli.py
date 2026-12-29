"""Command-line interface. Exit codes are documented in docs/cli.md."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, NoReturn, cast

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from traceeval import __version__
from traceeval import instrumentation as otel
from traceeval.agents import load_agent_config
from traceeval.agents.config import ConfigError
from traceeval.costs import Budget, BudgetError, load_prices
from traceeval.datasets import DatasetError, Split, load_dataset
from traceeval.gate import ExitCode, evaluate_gate, load_gate_config
from traceeval.judge import Judge, load_judge_config
from traceeval.privacy import PrivacyPolicy
from traceeval.regression import Outcome, compare_runs
from traceeval.report import comparison_markdown, format_metric, gate_markdown, run_markdown
from traceeval.runner import RunRecord, compute_metrics, judge_cases, run_evaluation
from traceeval.spans import CallbackExporter
from traceeval.storage import Store

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Observe and evaluate AI agents.")
dataset_app = typer.Typer(no_args_is_help=True, help="Inspect golden datasets.")
traces_app = typer.Typer(no_args_is_help=True, help="Export and delete stored traces.")
app.add_typer(dataset_app, name="dataset")
app.add_typer(traces_app, name="traces")
out = Console()
err = Console(stderr=True)

DEFAULT_DB = Path("data/traceeval.db")
DEFAULT_DATASET = Path("datasets/golden/1.0.0")
DEFAULT_PRICES = Path("configs/pricing/prices.yaml")
Db = Annotated[Path, typer.Option("--db", envvar="TRACEEVAL_DB", help="SQLite database file.")]
DatasetPath = Annotated[Path, typer.Option("--dataset", "-d", help="Dataset directory.")]


def _fail(message: str, code: int = ExitCode.USAGE) -> NoReturn:
    err.print(f"[bold red]error:[/] {message}", highlight=False)
    raise typer.Exit(int(code))


@contextmanager
def _errors() -> Iterator[None]:
    """Turn expected failures into a short message and a documented exit code."""
    try:
        yield
    except (ConfigError, DatasetError, BudgetError, ValueError) as error:
        _fail(str(error))


def load_run(path: Path) -> RunRecord:
    """Read a run file; unreadable evidence exits with code 3."""
    try:
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
    except OSError:
        _fail(f"run file not found: {path}", ExitCode.MISSING_EVIDENCE)
    except ValidationError as error:
        _fail(f"{path} is not a valid run file ({error.error_count()} problems)", ExitCode.MISSING_EVIDENCE)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


@app.callback(invoke_without_command=True)
def root(version: Annotated[bool, typer.Option("--version", help="Show the version.")] = False) -> None:
    if version:
        out.print(f"traceeval {__version__}")
        raise typer.Exit


@app.command()
def run(
    agent: Annotated[Path, typer.Option("--agent", "-a", help="Agent configuration file.")],
    dataset: DatasetPath = DEFAULT_DATASET,
    split: Annotated[str, typer.Option(help="dev, calibration or heldout.")] = "dev",
    allow_heldout: Annotated[bool, typer.Option(help="Permit held-out cases. Every use is logged.")] = False,
    repeats: Annotated[int, typer.Option(min=1, max=50)] = 1,
    limit: Annotated[int | None, typer.Option(min=1, help="Run only the first N cases.")] = None,
    judge: Annotated[Path | None, typer.Option(help="Judge configuration file.")] = None,
    evaluator: Annotated[list[str] | None, typer.Option(help="Use only these evaluators.")] = None,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Write the run as JSON.")] = None,
    budget: Annotated[float, typer.Option(min=0, help="Approved spend in USD.")] = 0.0,
    prices: Annotated[Path, typer.Option(help="Price list file.")] = DEFAULT_PRICES,
    capture_content: Annotated[bool, typer.Option(help="Store prompts and responses in traces.")] = False,
    db: Db = DEFAULT_DB,
) -> None:
    """Run an agent on a dataset, evaluate every case and store the traces."""
    with _errors():
        if split not in ("dev", "calibration", "heldout"):
            raise ValueError("split must be dev, calibration or heldout")
        policy = PrivacyPolicy(capture_content=capture_content)
        config = load_agent_config(agent)
        data = load_dataset(dataset)
        grader = Judge(load_judge_config(judge)) if judge else None
        store = Store(db, policy)
        otel.init("traceeval-runner", exporter=CallbackExporter(store.add_spans), policy=policy)
        try:
            with out.status("Starting") as status:
                record = run_evaluation(
                    config,
                    data,
                    budget=Budget(budget, load_prices(prices)),
                    split=cast(Split, split),
                    allow_heldout=allow_heldout,
                    repeats=repeats,
                    evaluators=evaluator or None,
                    judge=grader,
                    limit=limit,
                    progress=lambda done, total, name: status.update(f"{done}/{total} {name}"),
                )
        finally:
            otel.shutdown()
        store.put("run", record.run_id, record.model_dump(mode="json"), record.status)
        if split == "heldout":
            entry = {
                "run_id": record.run_id,
                "agent": config.name,
                "version": config.version,
                "hash": config.hash,
            }
            store.put("heldout_access", record.run_id, {**entry, "at": record.created_at})
        store.close()
    if output:
        _write(output, record.model_dump_json(indent=1) + "\n")
    _print_run(record)
    if output:
        out.print(f"Saved to {output}", highlight=False)


def _print_run(record: RunRecord) -> None:
    kind = "deterministic fixture" if record.execution_kind == "deterministic_fixture" else "language model"
    table = Table(title=f"{record.agent['name']} {record.agent['version']} · {record.run_id} · {kind}")
    table.add_column("Metric")
    table.add_column("Value", justify="right")
    table.add_column("Samples", justify="right")
    for name, metric in record.metrics.items():
        if metric.samples or metric.missing:
            table.add_row(name, format_metric(metric), str(metric.samples))
    out.print(table)
    failed = sorted({c.case_id for c in record.cases if not c.success})
    out.print(f"Failed cases: {', '.join(failed) if failed else 'none'}")


@app.command()
def evaluate(
    run_file: Annotated[Path, typer.Argument(help="Run file to evaluate again.")],
    dataset: DatasetPath = DEFAULT_DATASET,
    judge: Annotated[Path | None, typer.Option(help="Judge configuration file.")] = None,
    budget: Annotated[float, typer.Option(min=0)] = 0.0,
    prices: Annotated[Path, typer.Option()] = DEFAULT_PRICES,
    output: Annotated[Path | None, typer.Option("--output", "-o")] = None,
    db: Db = DEFAULT_DB,
) -> None:
    """Evaluate recorded outputs again, without running the agent."""
    from traceeval.evaluators import EvaluationContext, evaluate_case, evaluator_set_hash

    record = load_run(run_file)
    with _errors():
        data = load_dataset(dataset)
        if data.hash != record.dataset["hash"]:
            raise DatasetError("the dataset does not match the one used for this run")
        for item in record.cases:
            context = EvaluationContext(data.case(item.case_id), item.result, data.schemas)
            item.evaluations = evaluate_case(context)
        record.evaluators = {"hash": evaluator_set_hash(), "selected": "all"}
        if judge:
            grader = Judge(load_judge_config(judge))
            spend = Budget(budget, load_prices(prices))
            spend.authorize(grader.config.model)
            store = Store(db)
            otel.init("traceeval-judge", exporter=CallbackExporter(store.add_spans))
            with out.status("Judging") as status:
                judge_cases(record.cases, grader, spend, lambda i, n, name: status.update(f"{i}/{n} {name}"))
            otel.shutdown()
            store.close()
            record.judge = grader.config.model_dump(mode="json") | {"hash": grader.config.hash}
        record.metrics = compute_metrics(record.cases)
    if output:
        _write(output, record.model_dump_json(indent=1) + "\n")
    _print_run(record)


@app.command()
def compare(
    baseline: Annotated[Path, typer.Argument(help="Baseline run file.")],
    candidate: Annotated[Path, typer.Argument(help="Candidate run file.")],
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Write .json or .md.")] = None,
    db: Db = DEFAULT_DB,
) -> None:
    """Compare two runs. Exits 0 unless the runs are not comparable."""
    result = compare_runs(load_run(baseline), load_run(candidate))
    store = Store(db)
    store.put("comparison", result.comparison_id, result.model_dump(mode="json"), result.overall.value)
    store.close()
    text = comparison_markdown(result)
    if output:
        _write(output, result.model_dump_json(indent=1) + "\n" if output.suffix == ".json" else text)
    out.print(Markdown(text))
    if result.overall is Outcome.INVALID:
        raise typer.Exit(int(ExitCode.INVALID_COMPARISON))


@app.command()
def gate(
    candidate: Annotated[Path, typer.Argument(help="Candidate run file.")],
    config: Annotated[Path, typer.Option("--config", "-c", help="Gate configuration file.")],
    baseline: Annotated[Path | None, typer.Option("--baseline", "-b", help="Baseline run file.")] = None,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Write the decision as JSON.")] = None,
    summary: Annotated[
        Path | None, typer.Option(envvar="GITHUB_STEP_SUMMARY", help="Append Markdown to this file.")
    ] = None,
    db: Db = DEFAULT_DB,
) -> None:
    """Apply a quality gate. Exit codes: 0 pass, 1 fail, 2 usage, 3 missing evidence, 4 not comparable."""
    with _errors():
        settings = load_gate_config(config)
    if settings.needs_baseline and baseline is None:
        _fail("this gate has regression criteria, so --baseline is required", ExitCode.MISSING_EVIDENCE)
    reference = load_run(baseline) if baseline else None
    source = "github-actions" if os.environ.get("GITHUB_ACTIONS") == "true" else "local"
    decision = evaluate_gate(settings, load_run(candidate), reference, source=source)
    store = Store(db)
    store.put("gate", decision.gate_id, decision.model_dump(mode="json"), "pass" if decision.passed else "fail")
    store.close()
    text = gate_markdown(decision)
    if output:
        _write(output, decision.model_dump_json(indent=1) + "\n")
    if summary:
        with summary.open("a", encoding="utf-8") as handle:
            handle.write(text)
    out.print(Markdown(text))
    raise typer.Exit(decision.exit_code)


@app.command()
def report(
    run_file: Annotated[Path, typer.Argument(help="Run file.")],
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Markdown file.")] = None,
) -> None:
    """Render a run as Markdown."""
    text = run_markdown(load_run(run_file))
    if output:
        _write(output, text)
        out.print(f"Saved to {output}", highlight=False)
    else:
        out.print(Markdown(text))


@app.command("import")
def import_run(
    files: Annotated[list[Path], typer.Argument(help="Run, comparison or gate JSON files.")],
    db: Db = DEFAULT_DB,
) -> None:
    """Load recorded results into the local database for the dashboard."""
    from traceeval.gate import GateDecision
    from traceeval.regression import Comparison

    store = Store(db)
    for path in files:
        try:
            body: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            if "gate_id" in body:
                decision = GateDecision.model_validate(body)
                store.put("gate", decision.gate_id, body, "pass" if decision.passed else "fail")
            elif "comparison_id" in body:
                item = Comparison.model_validate(body)
                store.put("comparison", item.comparison_id, body, item.overall.value)
            else:
                record = RunRecord.model_validate(body)
                store.put("run", record.run_id, body, record.status)
        except (OSError, ValueError) as error:
            _fail(f"cannot import {path}: {type(error).__name__}", ExitCode.MISSING_EVIDENCE)
    store.close()
    out.print(f"Imported {len(files)} file(s).")


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65535)] = 8321,
    db: Db = DEFAULT_DB,
) -> None:
    """Start the API and dashboard on this machine."""
    import uvicorn

    from traceeval.api import Settings, create_app

    with _errors():
        settings = Settings.from_environment(db=db)
        settings.check_bind(host)
    uvicorn.run(create_app(settings), host=host, port=port, log_level="warning", server_header=False)


@dataset_app.command("validate")
def dataset_validate(path: Annotated[Path, typer.Argument()] = DEFAULT_DATASET) -> None:
    """Validate a dataset, including leakage checks between splits."""
    with _errors():
        summary = load_dataset(path).summary()
    out.print(f"{summary['name']} {summary['version']} is valid: {summary['cases']} cases, hash {summary['hash']}")
    for suite, splits in summary["by_suite"].items():
        out.print(f"  {suite}: " + ", ".join(f"{k} {v}" for k, v in splits.items()))


@dataset_app.command("export")
def dataset_export(output: Annotated[Path, typer.Argument()], dataset: DatasetPath = DEFAULT_DATASET) -> None:
    """Export all cases as JSON Lines."""
    with _errors():
        _write(output, load_dataset(dataset).to_jsonl())
    out.print(f"Saved to {output}", highlight=False)


@traces_app.command("export")
def traces_export(
    output: Annotated[Path, typer.Argument(help="JSON Lines file.")],
    run_id: Annotated[str | None, typer.Option(help="Only traces of this run.")] = None,
    db: Db = DEFAULT_DB,
) -> None:
    """Export redacted traces, one JSON object per line."""
    store = Store(db)
    lines: list[str] = []
    while page := store.list_traces(run_id=run_id, limit=500, offset=len(lines))["items"]:
        lines += [json.dumps(store.get_trace(t["trace_id"]), ensure_ascii=False) for t in page]
    store.close()
    _write(output, "\n".join(lines) + ("\n" if lines else ""))
    out.print(f"Exported {len(lines)} traces.")


@traces_app.command("purge")
def traces_purge(
    older_than_days: Annotated[float, typer.Option(min=0, help="Delete traces older than this.")],
    db: Db = DEFAULT_DB,
) -> None:
    """Permanently delete old traces."""
    store = Store(db)
    removed = store.purge(older_than_days)
    store.close()
    out.print(f"Deleted {removed} traces.")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        # Windows consoles may default to a code page that cannot print the status symbols.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    app()
