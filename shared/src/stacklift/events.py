"""Ticket events: the conversation, the agent trace and status changes in one log."""

import json
from decimal import Decimal
from typing import Any

CUSTOMER = "customer"
STAFF = "staff"


def message(actor: str, text: str) -> dict[str, Any]:
    return {"type": "message", "actor": actor, "visibility": CUSTOMER, "payload": {"text": text}}


def notice(text: str) -> dict[str, Any]:
    return {"type": "notice", "actor": "system", "visibility": CUSTOMER, "payload": {"text": text}}


def staff_event(event_type: str, payload: dict[str, Any], actor: str = "system") -> dict[str, Any]:
    return {"type": event_type, "actor": actor, "visibility": STAFF, "payload": storable(payload)}


def status_change(old: str, new: str, reason: str = "") -> dict[str, Any]:
    return staff_event("status", {"from": old, "to": new, "reason": reason})


def from_agent(trace: dict[str, Any]) -> dict[str, Any]:
    """The runtime app reports its own failures as {"error": ...} without a type."""
    payload = {key: value for key, value in trace.items() if key != "type"}
    default_type = "error" if "error" in trace else "unknown"
    return staff_event(str(trace.get("type", default_type)), payload, actor="ai")


def visible_to_customer(event: dict[str, Any]) -> bool:
    return event.get("visibility") == CUSTOMER


def storable(value: Any) -> Any:
    """DynamoDB stores numbers as Decimal and refuses floats."""
    return json.loads(json.dumps(value, default=str), parse_float=Decimal)
