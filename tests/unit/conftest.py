import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import boto3
import pytest
from moto import mock_aws

from stacklift.clock import to_iso
from stacklift.rules import BusinessRules
from stacklift.store import open_store
from stacklift.tools.context import ToolContext

PREFIX = "test-"
NOW = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)

KEYS = {
    "customers": [("customer_id", "S")],
    "sellers": [("seller_id", "S")],
    "orders": [("order_id", "S")],
    "seller_cases": [("case_id", "S")],
    "tickets": [("ticket_id", "S")],
    "ticket_events": [("ticket_id", "S"), ("seq", "N")],
    "approvals": [("approval_id", "S")],
    "transactions": [("txn_id", "S")],
    "metrics": [("day", "S"), ("metric", "S")],
}
INDEXES = {
    "orders": {"by_customer": [("customer_id", "S"), ("placed_at", "S")]},
    "seller_cases": {"by_order": [("order_id", "S")]},
    "tickets": {
        "by_customer": [("customer_id", "S"), ("updated_at", "S")],
        "by_status": [("status", "S"), ("updated_at", "S")],
        "by_order": [("order_id", "S"), ("created_at", "S")],
    },
    "approvals": {"by_status": [("status", "S"), ("created_at", "S")]},
    "transactions": {"by_ticket": [("ticket_id", "S")], "by_order": [("order_id", "S")]},
}


@pytest.fixture
def aws(monkeypatch):
    # A shared AWS config file can set endpoint_url, which would send calls past moto.
    for name in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    boto3.DEFAULT_SESSION = None
    with mock_aws():
        yield


@pytest.fixture
def store(aws):
    dynamodb = boto3.resource("dynamodb")
    for name, keys in KEYS.items():
        _create_table(dynamodb, name, keys, INDEXES.get(name, {}))
    return open_store(dynamodb, PREFIX)


@pytest.fixture
def world(store):
    return World(store)


class World:
    """A small marketplace: one customer, two sellers, a few orders, one open ticket."""

    def __init__(self, store):
        self.store = store
        self.labels: dict[str, str] = {}
        store.customers.put(customer("C-1", "Asha Rao"))
        store.customers.put(customer("C-2", "Ben Ode"))
        store.sellers.put(seller("S-MKT", "MARKETPLACE"))
        store.sellers.put(seller("S-3P", "SELLER", return_window_days=14, restocking_fee_pct=10))

    def order(self, order_id: str, **overrides) -> dict:
        order = make_order(order_id, **overrides)
        self.store.orders.put(order)
        return order

    def ticket(self, ticket_id: str = "T-1", **overrides) -> dict:
        ticket = {
            "ticket_id": ticket_id,
            "customer_id": "C-1",
            "status": "AGENT_WORKING",
            "created_at": to_iso(NOW),
            "updated_at": to_iso(NOW),
            **overrides,
        }
        self.store.tickets.create(ticket)
        return ticket

    def context(self, ticket: dict, rules: BusinessRules | None = None, **customer) -> ToolContext:
        person = {**self.store.customers.get(ticket["customer_id"]), **customer}
        return ToolContext(
            self.store, rules or BusinessRules(), NOW, ticket, person, self._save_label
        )

    def _save_label(self, rma_id: str, text: str) -> str:
        self.labels[rma_id] = text
        return f"https://labels.example/{rma_id}"


def customer(customer_id: str, name: str) -> dict:
    return {"customer_id": customer_id, "name": name, "tier": "standard", "flags": []}


def seller(seller_id: str, fulfillment: str, **extra) -> dict:
    return {
        "seller_id": seller_id,
        "name": f"Seller {seller_id}",
        "fulfillment": fulfillment,
        **extra,
    }


def make_order(order_id: str, **overrides) -> dict:
    order = {
        "order_id": order_id,
        "customer_id": "C-1",
        "seller_id": "S-MKT",
        "status": "DELIVERED",
        "placed_at": to_iso(NOW - timedelta(days=10)),
        "delivered_at": to_iso(NOW - timedelta(days=5)),
        "items": [item("I-1", Decimal("45.00"))],
        "shipping_address": {
            "line1": "1 Main St",
            "city": "Austin",
            "postal_code": "78701",
            "country": "US",
        },
    }
    return {**order, **overrides}


def item(item_id: str, price: Decimal, category: str = "home", qty: int = 1) -> dict:
    return {
        "item_id": item_id,
        "sku": f"SKU-{item_id}",
        "title": f"Item {item_id}",
        "category": category,
        "price": price,
        "qty": qty,
    }


def _create_table(dynamodb, name: str, keys: list, indexes: dict) -> None:
    attributes = dict(keys)
    for index_keys in indexes.values():
        attributes.update(dict(index_keys))
    params = {
        "TableName": f"{PREFIX}{name}",
        "KeySchema": _key_schema(keys),
        "AttributeDefinitions": [
            {"AttributeName": n, "AttributeType": t} for n, t in attributes.items()
        ],
        "BillingMode": "PAY_PER_REQUEST",
    }
    if indexes:
        params["GlobalSecondaryIndexes"] = [
            {
                "IndexName": index,
                "KeySchema": _key_schema(index_keys),
                "Projection": {"ProjectionType": "ALL"},
            }
            for index, index_keys in indexes.items()
        ]
    dynamodb.create_table(**params)


def _key_schema(keys: list) -> list:
    types = ("HASH", "RANGE")
    return [{"AttributeName": name, "KeyType": types[i]} for i, (name, _) in enumerate(keys)]
