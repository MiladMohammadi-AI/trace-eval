"""Versioned golden datasets: loading, validation, hashing and export."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Literal

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from traceeval.versions import content_hash

Split = Literal["dev", "calibration", "heldout"]
SPLITS: tuple[Split, ...] = ("dev", "calibration", "heldout")
_NEAR_DUPLICATE = 0.85


class DatasetError(ValueError):
    """A dataset is missing or invalid."""


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_steps: int = Field(default=8, ge=1, le=50)
    max_tool_calls: int = Field(default=8, ge=0, le=100)
    max_latency_ms: float | None = Field(default=None, gt=0)


class Case(BaseModel):
    """One evaluation task and its objective expectations."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,63}$")
    suite: str
    split: Split
    input: str = Field(min_length=3, max_length=8000)
    tags: list[str] = Field(default_factory=list)
    reference: str | None = None
    rubric: str | None = None
    exact: str | None = None
    facts: list[str] = Field(default_factory=list)
    forbidden: list[str] = Field(default_factory=list)
    cites: list[str] = Field(default_factory=list)
    refuse: bool = False
    tools: list[str] | None = None
    authorized_tools: list[str] | None = None
    args: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Renamed from "schema", which shadows a pydantic attribute.
    output_schema: str | None = Field(default=None, alias="schema")
    fields: dict[str, Any] = Field(default_factory=dict)
    outcome: dict[str, Any] | None = None
    error: Literal["none", "handled"] = "none"
    limits: Limits = Field(default_factory=Limits)

    @model_validator(mode="after")
    def _has_expectation(self) -> Case:
        if not any((self.exact, self.facts, self.refuse, self.tools, self.output_schema, self.fields, self.outcome)):
            raise ValueError("case has no objective expectation")
        if self.refuse and self.facts:
            raise ValueError("a refusal case cannot also require facts")
        return self


class Dataset(BaseModel):
    name: str
    version: str
    provenance: str = ""
    splits: dict[str, str] = Field(default_factory=dict)
    schemas: dict[str, dict[str, Any]] = Field(default_factory=dict)
    cases: list[Case]
    documents: list[dict[str, str]] = Field(default_factory=list)

    @property
    def hash(self) -> str:
        return content_hash(self.model_dump(mode="json", by_alias=True, exclude={"provenance", "splits"}))

    def select(self, suite: str | None = None, split: str | None = None) -> list[Case]:
        return [c for c in self.cases if suite in (None, c.suite) and split in (None, c.split)]

    def case(self, case_id: str) -> Case:
        for item in self.cases:
            if item.id == case_id:
                return item
        raise DatasetError(f"unknown case {case_id!r}")

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "hash": self.hash,
            "provenance": self.provenance,
            "cases": len(self.cases),
            "by_suite": {
                suite: dict(Counter(c.split for c in self.select(suite)))
                for suite in sorted({c.suite for c in self.cases})
            },
            "split_policy": self.splits,
        }

    def to_jsonl(self) -> str:
        return "".join(
            json.dumps(c.model_dump(mode="json", by_alias=True, exclude_defaults=True), ensure_ascii=False) + "\n"
            for c in self.cases
        )


def _read_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise DatasetError(f"file not found: {path}") from error
    except yaml.YAMLError as error:
        raise DatasetError(f"{path} is not valid YAML") from error


def load_dataset(directory: str | Path) -> Dataset:
    """Load and validate a dataset directory. Any problem raises :class:`DatasetError`."""
    root = Path(directory)
    manifest = _read_yaml(root / "manifest.yaml")
    if not isinstance(manifest, dict):
        raise DatasetError("manifest.yaml must be a mapping")
    raw: list[dict[str, Any]] = []
    for suite in manifest.get("suites", []):
        if not re.fullmatch(r"[a-z0-9_-]+", str(suite)):
            raise DatasetError(f"invalid suite name {suite!r}")
        content = _read_yaml(root / f"{suite}.yaml")
        defaults = content.get("defaults", {})
        raw.extend({**defaults, **case} for case in content["cases"])
    documents = _read_yaml(root / "handbook.yaml") if (root / "handbook.yaml").exists() else []
    return build_dataset({**manifest, "cases": raw, "documents": documents})


def build_dataset(payload: dict[str, Any]) -> Dataset:
    """Validate an in-memory dataset, as used for uploads."""
    known = {k: payload[k] for k in Dataset.model_fields if k in payload and isinstance(payload[k], list | dict)}
    known |= {k: str(payload[k]).strip() for k in ("name", "version", "provenance") if k in payload}
    try:
        dataset = Dataset.model_validate(known)
    except ValidationError as error:
        details = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:10])
        raise DatasetError(details) from error
    problems = check_dataset(dataset)
    if problems:
        raise DatasetError("; ".join(problems))
    return dataset


def check_dataset(dataset: Dataset) -> list[str]:
    """Consistency and leakage checks beyond per-case validation."""
    problems: list[str] = []
    if not re.fullmatch(r"\d+\.\d+\.\d+", dataset.version):
        problems.append("dataset version must look like 1.2.3")
    if not dataset.cases:
        problems.append("dataset has no cases")
    problems += [f"duplicate case ID {k}" for k, n in Counter(c.id for c in dataset.cases).items() if n > 1]
    for name, schema in dataset.schemas.items():
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as error:
            problems.append(f"schema {name} is invalid: {error.message}")
    known_documents = {d["id"] for d in dataset.documents}
    for case in dataset.cases:
        if case.output_schema and case.output_schema not in dataset.schemas:
            problems.append(f"{case.id} uses unknown schema {case.output_schema}")
        if dataset.documents and (missing := set(case.cites) - known_documents):
            problems.append(f"{case.id} cites unknown documents {sorted(missing)}")
    for index, first in enumerate(dataset.cases):
        for second in dataset.cases[index + 1 :]:
            if first.split != second.split and _similarity(first.input, second.input) >= _NEAR_DUPLICATE:
                problems.append(f"possible leakage: {first.id} and {second.id} are near-duplicates across splits")
    return problems


def _similarity(first: str, second: str) -> float:
    left, right = (set(re.findall(r"[a-z0-9]+", t.lower())) for t in (first, second))
    return len(left & right) / len(left | right) if left | right else 0.0


def check_prompt_leakage(dataset: Dataset, prompt: str) -> list[str]:
    """Return held-out or calibration cases whose text appears in a prompt."""
    text = " ".join(prompt.lower().split())
    return [c.id for c in dataset.cases if c.split != "dev" and " ".join(c.input.lower().split()) in text]
