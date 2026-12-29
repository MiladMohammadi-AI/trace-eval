"""Golden dataset, version hashing, agents, model providers and budget."""

from __future__ import annotations

import copy
import json

import httpx
import pytest

from tests.conftest import ScriptedModel
from traceeval.agents import Agent
from traceeval.agents.config import ConfigError, ModelConfig, ModelParams, load_agent_config
from traceeval.agents.models import ModelError, ModelReply, OllamaModel, OpenAICompatibleModel
from traceeval.costs import Budget, BudgetError, PriceList
from traceeval.datasets import DatasetError, build_dataset, check_prompt_leakage, load_dataset
from traceeval.versions import content_hash, diff_configs


def test_shipped_dataset(dataset):
    summary = dataset.summary()
    assert summary["cases"] == 76
    assert set(summary["by_suite"]) == {"knowledge", "support", "automation"}
    assert all(s["dev"] >= 8 for s in summary["by_suite"].values())
    assert len({c.id for c in dataset.cases}) == 76


def test_dataset_hash_tracks_content(dataset):
    changed = copy.deepcopy(dataset)
    changed.cases[0].input += "?"
    assert changed.hash != dataset.hash
    assert copy.deepcopy(dataset).hash == dataset.hash


def _payload(**extra):
    case = {"id": "one-1", "suite": "knowledge", "split": "dev", "input": "How many days of leave?", "facts": ["25"]}
    return {"name": "x", "version": "1.0.0", "cases": [{**case, **extra}]}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"split": "secret"}, "split"),
        ({"facts": []}, "no objective expectation"),
        ({"refuse": True}, "refusal"),
        ({"schema": "nope"}, "unknown schema"),
        ({"extra_key": 1}, "extra_key"),
        ({"id": "Bad ID"}, "id"),
    ],
)
def test_invalid_cases(change, message):
    with pytest.raises(DatasetError, match=message):
        build_dataset(_payload(**change))


def test_duplicate_ids_and_leakage_between_splits():
    payload = _payload()
    payload["cases"].append({**payload["cases"][0], "split": "heldout"})
    with pytest.raises(DatasetError, match=r"duplicate case ID.*possible leakage"):
        build_dataset(payload)


def test_missing_dataset(tmp_path):
    with pytest.raises(DatasetError, match="file not found"):
        load_dataset(tmp_path)


def test_prompt_leakage_check(dataset):
    held = next(c for c in dataset.cases if c.split == "heldout")
    assert check_prompt_leakage(dataset, f"Example:  {held.input.upper()}") == [held.id]


def test_hash_and_diff():
    assert content_hash({"a": 1, "b": 2}) == content_hash({"b": 2, "a": 1})
    changes = diff_configs({"a": {"x": 1, "y": 2}}, {"a": {"x": 1, "y": 3, "z": 4}})
    assert [(c["path"], c["change"]) for c in changes] == [("a.y", "changed"), ("a.z", "added")]


def test_config_hash_covers_behaviour_only(config):
    first, second = config("knowledge-baseline"), config("knowledge-candidate-regressed")
    assert first.hash == first.model_copy(update={"version": "9.9.9"}).hash
    assert first.hash != second.hash
    left, right = first.component_hashes(), second.component_hashes()
    assert {k for k in left if left[k] != right[k]} == {"retrieval"}


def test_invalid_agent_config(tmp_path):
    path = tmp_path / "a.yaml"
    path.write_text("name: x\nsurprise: 1\nprompt: {name: p, version: '1', text: t}\n")
    with pytest.raises(ConfigError, match="surprise"):
        load_agent_config(path)


def test_agent_is_deterministic(config, dataset):
    agent = Agent(config("knowledge-baseline"), documents=dataset.documents)
    question = dataset.case("kn-006").input
    assert agent.run(question).output == agent.run(question).output


def test_unavailable_tool_and_bad_arguments_do_not_run(config, dataset):
    calls = [
        {"id": "1", "name": "delete_everything", "arguments": {}},
        {"id": "2", "name": "issue_refund", "arguments": {"order_id": "ORD-1002; DROP"}},
        {"id": "3", "name": "issue_refund", "arguments": {"order_id": "ORD-1002", "extra": 1}},
    ]
    model = ScriptedModel(ModelReply(tool_calls=calls), "done")
    result = Agent(config("support-baseline"), schemas=dataset.schemas, model=model).run("x")
    assert [t.status for t in result.tool_calls] == ["error"] * 3
    assert result.state["refunds"] == []


def test_agent_stops_at_step_limit_and_reports_model_errors(config):
    loop = ModelReply(tool_calls=[{"id": "1", "name": "check_inventory", "arguments": {"sku": "SKU-101"}}])
    result = Agent(config("automation-baseline"), model=ScriptedModel(loop)).run("x")
    assert result.steps == 8 and "without a final answer" in result.error
    failed = Agent(config("automation-baseline"), model=ScriptedModel(ModelError("down"))).run("x")
    assert failed.error == "ModelError: down"


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://model.test")


def test_ollama_stream_usage_and_ignored_thinking():
    lines = [
        {"message": {"thinking": "private"}},
        {"message": {"content": "Hel"}},
        {"message": {"content": "lo"}},
        {"done": True, "done_reason": "stop", "prompt_eval_count": 9, "eval_count": 2, "eval_duration": 5_000_000},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "m", "digest": "abcdef0123456789"}]})
        assert json.loads(request.content)["options"]["seed"] == 7
        return httpx.Response(200, text="\n".join(map(json.dumps, lines)))

    reply = OllamaModel(ModelConfig(provider="ollama", id="m"), _client(handler)).chat([], params=ModelParams())
    assert (reply.content, reply.input_tokens, reply.output_tokens) == ("Hello", 9, 2)
    assert reply.compute_ms == 5 and reply.model_digest == "abcdef012345"
    assert reply.time_to_first_token_ms is not None
    assert "private" not in repr(reply)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, text='{"error": "no model"}'),
        httpx.Response(200, text='{"message": {"content": "cut off"}}'),
    ],
)
def test_ollama_failures(response):
    model = OllamaModel(ModelConfig(provider="ollama", id="m"), _client(lambda _: response))
    with pytest.raises(ModelError):
        model.chat([], params=ModelParams())


def test_openai_compatible_provider(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        call = {"id": "c", "function": {"name": "t", "arguments": '{"a": 1}'}}
        return httpx.Response(
            200, json={"choices": [{"message": {"tool_calls": [call]}}], "usage": {"prompt_tokens": 3}}
        )

    config = ModelConfig(provider="openai_compatible", id="m", base_url="http://model.test", api_key_env="TE_KEY")
    with pytest.raises(ModelError, match="TE_KEY is not set"):
        OpenAICompatibleModel(config)
    monkeypatch.setenv("TE_KEY", "k")
    history = [{"role": "assistant", "tool_calls": [{"id": "c", "function": {"name": "t", "arguments": {"a": 1}}}]}]
    reply = OpenAICompatibleModel(config, _client(handler)).chat(history, params=ModelParams(), schema={})
    assert reply.tool_calls == [{"id": "c", "name": "t", "arguments": {"a": 1}}]
    assert (reply.input_tokens, reply.output_tokens) == (3, None)
    assert seen["messages"][0]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'


def test_budget_blocks_paid_and_unknown_models():
    prices = PriceList(version="t", prices={"x/paid": {"input_per_million": 2, "output_per_million": 4}})
    paid = ModelConfig.model_construct(provider="x", id="paid")
    with pytest.raises(BudgetError, match="approved budget is 0"):
        Budget(0, prices).authorize(paid)
    with pytest.raises(BudgetError, match="no price"):
        Budget(5, prices).authorize(ModelConfig.model_construct(provider="x", id="other"))
    budget = Budget(0.001, prices)
    budget.authorize(paid)
    cost = prices.estimate("x", "paid", 100, 100)
    assert cost == pytest.approx(0.0006)
    budget.charge(cost, paid=True)
    with pytest.raises(BudgetError, match="exceeds"):
        budget.charge(cost, paid=True)
    with pytest.raises(BudgetError, match="did not report usage"):
        budget.charge(prices.estimate("x", "paid", None, 5), paid=True)
