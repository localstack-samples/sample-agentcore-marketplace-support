"""Business rules kept in SSM Parameter Store and read on every tool call."""

import json
from dataclasses import dataclass, fields
from decimal import Decimal
from typing import Any

RULE_TYPES = {
    "auto_refund_limit_usd": Decimal,
    "return_window_days_default": int,
    "non_returnable_categories": json.loads,
    "guarantee_auto_approve_limit_usd": Decimal,
    "guarantee_seller_sla_hours": int,
    "guarantee_claim_window_days": int,
    "repeat_contact_threshold": int,
    "repeat_contact_window_days": int,
    "reopen_window_days": int,
    "auto_close_after_hours": int,
}


@dataclass(frozen=True)
class BusinessRules:
    auto_refund_limit_usd: Decimal = Decimal("150")
    return_window_days_default: int = 30
    non_returnable_categories: tuple[str, ...] = ("gift_cards", "perishables", "digital")
    guarantee_auto_approve_limit_usd: Decimal = Decimal("100")
    guarantee_seller_sla_hours: int = 48
    guarantee_claim_window_days: int = 90
    repeat_contact_threshold: int = 3
    repeat_contact_window_days: int = 14
    reopen_window_days: int = 7
    auto_close_after_hours: int = 24


def load_rules(ssm_client, path: str) -> BusinessRules:
    raw = _read_parameters(ssm_client, path)
    known = {f.name for f in fields(BusinessRules)}
    values = {name: _convert(name, text) for name, text in raw.items() if name in known}
    return BusinessRules(**values)


def default_parameters() -> dict[str, str]:
    defaults = BusinessRules()
    return {f.name: _render(getattr(defaults, f.name)) for f in fields(BusinessRules)}


def _read_parameters(ssm_client, path: str) -> dict[str, str]:
    prefix = path.rstrip("/") + "/"
    values = {}
    for page in ssm_client.get_paginator("get_parameters_by_path").paginate(Path=prefix):
        for parameter in page["Parameters"]:
            values[parameter["Name"].removeprefix(prefix)] = parameter["Value"]
    return values


def _convert(name: str, text: str) -> Any:
    value = RULE_TYPES[name](text)
    return tuple(value) if isinstance(value, list) else value


def _render(value) -> str:
    return json.dumps(list(value)) if isinstance(value, tuple) else str(value)
