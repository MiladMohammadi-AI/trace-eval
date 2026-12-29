"""Agent configuration and component-level version identifiers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from traceeval.versions import content_hash


class ConfigError(ValueError):
    """A configuration file is missing or invalid."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelConfig(_Strict):
    # "fixture" is a deterministic rule-based stand-in, not a language model.
    provider: Literal["fixture", "ollama", "openai_compatible"]
    id: str
    base_url: str | None = None
    api_key_env: str | None = None


class ModelParams(_Strict):
    temperature: float = Field(default=0.0, ge=0, le=2)
    seed: int = 7
    max_tokens: int = Field(default=300, ge=1, le=8192)
    context_tokens: int = Field(default=4096, ge=512)
    timeout_s: float = Field(default=300, gt=0)


class PromptConfig(_Strict):
    name: str
    version: str
    text: str


class RetrievalConfig(_Strict):
    top_k: int = Field(default=3, ge=1, le=20)
    min_score: float = Field(default=0.05, ge=0, le=1)
    title_weight: int = Field(default=1, ge=0, le=5)


class RetryConfig(_Strict):
    max_attempts: int = Field(default=1, ge=1, le=5)


class AgentConfig(_Strict):
    name: str
    version: str
    description: str = ""
    suite: Literal["knowledge", "support", "automation"]
    model: ModelConfig
    params: ModelParams = Field(default_factory=ModelParams)
    prompt: PromptConfig
    retrieval: RetrievalConfig | None = None
    tools: dict[str, str] = Field(default_factory=dict, description="Tool name to description")
    retry: RetryConfig = Field(default_factory=RetryConfig)
    max_steps: int = Field(default=8, ge=1, le=50)

    @property
    def is_fixture(self) -> bool:
        return self.model.provider == "fixture"

    @property
    def execution_kind(self) -> str:
        return "deterministic_fixture" if self.is_fixture else "llm"

    def behaviour(self) -> dict[str, Any]:
        """Everything that can change behaviour; names and descriptions are excluded."""
        return self.model_dump(mode="json", exclude={"name", "version", "description"})

    @property
    def hash(self) -> str:
        return content_hash(self.behaviour())

    def component_hashes(self) -> dict[str, str]:
        body = self.behaviour()
        parts = ("model", "params", "prompt", "retrieval", "tools", "retry")
        return {part: content_hash(body[part], 12) for part in parts}


def load_agent_config(path: str | Path) -> AgentConfig:
    file = Path(path)
    try:
        raw = yaml.safe_load(file.read_text(encoding="utf-8"))
        prompt = raw.get("prompt", {})
        if "file" in prompt:
            prompt["text"] = (file.parent / prompt.pop("file")).read_text(encoding="utf-8").strip()
        return AgentConfig.model_validate(raw)
    except FileNotFoundError as error:
        raise ConfigError(f"file not found: {error.filename}") from error
    except (yaml.YAMLError, AttributeError, TypeError) as error:
        raise ConfigError(f"{file} is not a valid YAML mapping") from error
    except ValidationError as error:
        details = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise ConfigError(f"{file}: {details}") from error
