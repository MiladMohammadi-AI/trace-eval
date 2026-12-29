"""Synthetic business tools with observable state.

Automation tools sleep for a few milliseconds to stand in for service latency.
These delays are simulated and are not measurements of any real system.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


class ToolError(Exception):
    """A permanent, expected tool failure such as an unknown record."""


class TransientToolError(ToolError):
    """A temporary failure that may succeed on retry."""


@dataclass
class World:
    """Fresh synthetic state for one case."""

    refunds: list[str] = field(default_factory=list)
    password_resets: list[str] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    tickets: list[str] = field(default_factory=list)
    purchase_orders: list[dict[str, Any]] = field(default_factory=list)
    notified: list[str] = field(default_factory=list)
    attempts: dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        return {
            "refunds": self.refunds,
            "password_resets": self.password_resets,
            "cancelled": self.cancelled,
            "ticket_count": len(self.tickets),
            "purchase_orders": self.purchase_orders,
            "notified": self.notified,
        }


def _order(order_id: str) -> int:
    number = int(order_id.removeprefix("ORD-"))
    if not 1001 <= number <= 1050:
        raise ToolError(f"order {order_id} was not found")
    return number


def _account(account_id: str) -> int:
    number = int(account_id.removeprefix("ACC-"))
    if not 301 <= number <= 320:
        raise ToolError(f"account {account_id} was not found")
    return number


def _sku(sku: str) -> int:
    number = int(sku.removeprefix("SKU-"))
    if not (101 <= number <= 120 or 201 <= number <= 220):
        raise ToolError(f"product {sku} was not found")
    return number


def lookup_order(world: World, order_id: str) -> dict[str, Any]:
    states = ("in transit", "delivered", "processing")
    return {"order_id": order_id, "status": states[_order(order_id) % 3]}


def issue_refund(world: World, order_id: str) -> dict[str, Any]:
    if _order(order_id) == 1005:
        raise ToolError("the 90-day refund window has closed")
    world.refunds.append(order_id)
    return {"order_id": order_id, "refunded": True}


def reset_password(world: World, email: str) -> dict[str, Any]:
    world.password_resets.append(email)
    return {"sent": True}


def check_subscription(world: World, account_id: str) -> dict[str, Any]:
    number = _account(account_id)
    return {
        "account_id": account_id,
        "plan": ("Basic", "Team")[number % 2],
        "renews": f"2027-03-{number % 28 + 1:02d}",
    }


def cancel_subscription(world: World, account_id: str) -> dict[str, Any]:
    _account(account_id)
    world.cancelled.append(account_id)
    return {"account_id": account_id, "cancelled": True}


def create_ticket(world: World, subject: str) -> dict[str, Any]:
    world.tickets.append(subject)
    return {"ticket_id": f"TCK-{len(world.tickets):03d}"}


def check_inventory(world: World, sku: str) -> dict[str, Any]:
    time.sleep(0.004)
    return {"sku": sku, "in_stock": _sku(sku) * 7 % 90}


def get_supplier(world: World, sku: str) -> dict[str, Any]:
    time.sleep(0.003)
    return {"sku": sku, "supplier": ("Alder Supply", "Birch Trading")[_sku(sku) % 2]}


def create_purchase_order(world: World, sku: str, quantity: int) -> dict[str, Any]:
    time.sleep(0.009)
    number = _sku(sku)
    world.attempts[sku] = world.attempts.get(sku, 0) + 1
    if number >= 200 and world.attempts[sku] == 1:
        raise TransientToolError("purchasing service is temporarily unavailable")
    world.purchase_orders.append({"sku": sku, "quantity": int(quantity)})
    return {"po_id": f"PO-{number}{int(quantity):03d}", "sku": sku, "quantity": int(quantity)}


def get_sales_report(world: World, region: str) -> dict[str, Any]:
    time.sleep(0.012)
    if region not in {"north", "south", "east", "west"}:
        raise ToolError(f"region {region} was not found")
    return {"region": region, "units_sold": 100 * len(region) + 40}


def send_notification(world: World, team: str) -> dict[str, Any]:
    time.sleep(0.005)
    world.notified.append(team)
    return {"team": team, "sent": True}


@dataclass(frozen=True)
class ToolSpec:
    function: Callable[..., dict[str, Any]]
    parameters: dict[str, dict[str, Any]]

    def definition(self, name: str, description: str) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": self.parameters,
                    "required": list(self.parameters),
                    "additionalProperties": False,
                },
            },
        }

    def check(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate model-supplied arguments before anything runs."""
        if set(arguments) != set(self.parameters):
            raise ToolError(f"expected arguments {sorted(self.parameters)}, got {sorted(arguments)}")
        clean: dict[str, Any] = {}
        for key, spec in self.parameters.items():
            value = arguments[key]
            if spec["type"] == "integer":
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    raise ToolError(f"{key} must be an integer") from None
                if not 1 <= value <= 10_000:
                    raise ToolError(f"{key} is out of range")
            elif not isinstance(value, str) or not re.fullmatch(spec.get("pattern", r"[\s\S]{1,500}"), value):
                raise ToolError(f"{key} is not valid")
            clean[key] = value
        return clean


_ORDER_ID = {"order_id": {"type": "string", "pattern": r"ORD-\d{4}", "description": "Order, such as ORD-1001"}}
_ACCOUNT_ID = {"account_id": {"type": "string", "pattern": r"ACC-\d{3}", "description": "Account, such as ACC-301"}}
_SKU = {"sku": {"type": "string", "pattern": r"SKU-\d{3}", "description": "Product, such as SKU-101"}}

CATALOG: dict[str, ToolSpec] = {
    "lookup_order": ToolSpec(lookup_order, _ORDER_ID),
    "issue_refund": ToolSpec(issue_refund, _ORDER_ID),
    "reset_password": ToolSpec(reset_password, {"email": {"type": "string", "pattern": r"[\w.+-]+@[\w-]+\.[\w.]*\w"}}),
    "check_subscription": ToolSpec(check_subscription, _ACCOUNT_ID),
    "cancel_subscription": ToolSpec(cancel_subscription, _ACCOUNT_ID),
    "create_ticket": ToolSpec(create_ticket, {"subject": {"type": "string", "description": "Short summary"}}),
    "check_inventory": ToolSpec(check_inventory, _SKU),
    "get_supplier": ToolSpec(get_supplier, _SKU),
    "create_purchase_order": ToolSpec(
        create_purchase_order, {**_SKU, "quantity": {"type": "integer", "description": "Units to order"}}
    ),
    "get_sales_report": ToolSpec(get_sales_report, {"region": {"type": "string", "pattern": "north|south|east|west"}}),
    "send_notification": ToolSpec(
        send_notification, {"team": {"type": "string", "pattern": "procurement|warehouse|finance"}}
    ),
}
