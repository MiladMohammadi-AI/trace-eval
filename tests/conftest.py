from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from traceeval import instrumentation as otel
from traceeval.agents import AgentConfig, load_agent_config
from traceeval.agents.models import ModelReply
from traceeval.costs import Budget, load_prices
from traceeval.datasets import Dataset, load_dataset
from traceeval.runner import RunRecord, run_evaluation
from traceeval.spans import CallbackExporter, SpanRecord

ROOT = Path(__file__).parent.parent


class ScriptedModel:
    """Returns prepared replies. Used only in tests."""

    provider = "scripted"

    def __init__(self, *replies: ModelReply | Exception | str) -> None:
        self.replies = list(replies)
        self.seen: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], **_: Any) -> ModelReply:
        self.seen.append(json.loads(json.dumps(messages)))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return ModelReply(content=reply) if isinstance(reply, str) else reply


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    return load_dataset(ROOT / "datasets/golden/1.0.0")


@pytest.fixture
def config() -> Callable[[str], AgentConfig]:
    return lambda name: load_agent_config(ROOT / f"configs/agents/{name}.yaml")


@pytest.fixture
def budget() -> Budget:
    return Budget(0, load_prices(ROOT / "configs/pricing/prices.yaml"))


@pytest.fixture
def spans() -> Iterator[list[SpanRecord]]:
    collected: list[SpanRecord] = []
    otel.init("test", exporter=CallbackExporter(collected.extend), batch=False)
    yield collected
    otel.shutdown()


@pytest.fixture(scope="session")
def runs(dataset: Dataset) -> dict[str, RunRecord]:
    prices = load_prices(ROOT / "configs/pricing/prices.yaml")
    names = [
        f"{s}-{v}" for s in ("knowledge", "support") for v in ("baseline", "candidate-good", "candidate-regressed")
    ]
    return {
        n: run_evaluation(load_agent_config(ROOT / f"configs/agents/{n}.yaml"), dataset, budget=Budget(0, prices))
        for n in names
    }
