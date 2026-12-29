"""Versioned prices, cost estimates and the experiment budget."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from traceeval.agents.config import ConfigError, ModelConfig


class BudgetError(RuntimeError):
    """A run would exceed, or cannot be checked against, the approved budget."""


class Price(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_per_million: float = Field(ge=0)
    output_per_million: float = Field(ge=0)


class PriceList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    currency: str = "USD"
    note: str = ""
    # Keys are "provider/model" or "provider/*".
    prices: dict[str, Price]

    def find(self, provider: str, model: str) -> Price | None:
        return self.prices.get(f"{provider}/{model}") or self.prices.get(f"{provider}/*")

    def estimate(self, provider: str, model: str, input_tokens: int | None, output_tokens: int | None) -> float | None:
        """Estimated cost, or ``None`` if the price or usage is unknown."""
        price = self.find(provider, model)
        if price is None:
            return None
        if price.input_per_million == price.output_per_million == 0:
            return 0.0
        if input_tokens is None or output_tokens is None:
            return None
        return (input_tokens * price.input_per_million + output_tokens * price.output_per_million) / 1e6


def load_prices(path: str | Path) -> PriceList:
    try:
        return PriceList.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise ConfigError(f"cannot read price list {path}: {type(error).__name__}") from error


class Budget:
    """Tracks estimated spend. The default budget is zero, so only free models run."""

    def __init__(self, limit_usd: float, prices: PriceList) -> None:
        self.limit = limit_usd
        self.prices = prices
        self.spent = 0.0

    def authorize(self, model: ModelConfig) -> None:
        price = self.prices.find(model.provider, model.id)
        if price is None:
            raise BudgetError(f"no price is configured for {model.provider}/{model.id}")
        if (price.input_per_million or price.output_per_million) and self.limit <= 0:
            raise BudgetError(f"{model.provider}/{model.id} is a paid model and the approved budget is 0")

    def charge(self, cost: float | None, *, paid: bool) -> None:
        if cost is None and paid:
            raise BudgetError("the provider did not report usage, so the budget cannot be enforced")
        self.spent += cost or 0.0
        if self.spent > self.limit and self.spent > 0:
            raise BudgetError(f"estimated spend {self.spent:.4f} exceeds the budget of {self.limit:.4f}")

    def is_paid(self, model: ModelConfig) -> bool:
        price = self.prices.find(model.provider, model.id)
        return price is None or bool(price.input_per_million or price.output_per_million)

    def describe(self) -> dict[str, Any]:
        return {"limit_usd": self.limit, "estimated_spend_usd": self.spent, "price_list": self.prices.version}
