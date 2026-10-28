"""Loads the StackLift demo data, the persona logins and the OpenRouter key into a stack.

Running it again resets tickets, approvals and transactions, and puts every order back
in its starting state, so tests and demos always start from the same data.
"""

import argparse
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import stack
from stacklift.clock import to_iso, utc_now
from stacklift.store import Store

SEED_DIR = stack.REPO_ROOT / "data" / "seed"
ACTIVITY_TABLES = {
    "tickets": ("ticket_id",),
    "ticket_events": ("ticket_id", "seq"),
    "approvals": ("approval_id",),
    "transactions": ("txn_id",),
    "metrics": ("day", "metric"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    target = parser.parse_args().target
    now = utc_now()
    store_secret(target)
    reset_activity(target)
    load_catalog(stack.store(target), now)
    load_earlier_tickets(stack.store(target), now)
    logins = create_personas(target)
    print_summary(target, logins)


def store_secret(target: str) -> None:
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise SystemExit("Set OPENROUTER_API_KEY (for example in .env) before you seed.")
    secret_arn = stack.outputs(target)["openrouter_secret_arn"]
    stack.client(target, "secretsmanager").put_secret_value(SecretId=secret_arn, SecretString=key)


def reset_activity(target: str) -> None:
    prefix = stack.outputs(target)["table_prefix"]
    dynamodb = stack.client(target, "dynamodb")
    for name, key_names in ACTIVITY_TABLES.items():
        table = f"{prefix}{name}"
        for page in dynamodb.get_paginator("scan").paginate(TableName=table):
            for item in page["Items"]:
                dynamodb.delete_item(TableName=table, Key={k: item[k] for k in key_names})


def load_catalog(store: Store, now: datetime) -> None:
    for customer in read("customers.json"):
        store.customers.put(customer_item(customer, now))
    for seller in read("sellers.json"):
        store.sellers.put(seller)
    for order in read("orders.json"):
        store.orders.put(order_item(order, now))
    for case in read("seller_cases.json"):
        store.seller_cases.put(seller_case_item(case, now))


def reset_orders(target: str, order_ids: set[str]) -> None:
    """Puts the given orders back to their seed state and removes their transactions."""
    store, now = stack.store(target), utc_now()
    table = f"{stack.outputs(target)['table_prefix']}transactions"
    dynamodb = stack.client(target, "dynamodb")
    for order in read("orders.json"):
        if order["order_id"] not in order_ids:
            continue
        store.orders.put(order_item(order, now))
        for entry in store.ledger.for_order(order["order_id"]):
            dynamodb.delete_item(TableName=table, Key={"txn_id": {"S": entry["txn_id"]}})


def load_earlier_tickets(store: Store, now: datetime) -> None:
    for earlier in read("earlier_tickets.json"):
        created = to_iso(now - timedelta(days=float(earlier["created_days_ago"])))
        ticket = {
            "ticket_id": str(uuid.uuid4()),
            "display_id": f"T-{1000 + store.metrics.next_number('ticket')}",
            "customer_id": earlier["customer_id"],
            "order_id": earlier["order_id"],
            "subject": earlier["subject"],
            "status": earlier["status"],
            "created_at": created,
            "updated_at": created,
            "reopened_count": 0,
        }
        if earlier["status"] == "CLOSED":
            ticket["closed_at"] = created
        store.tickets.create(ticket)


def create_personas(target: str) -> dict:
    seed = read("personas.json")
    password = persona_password(target, seed["demo_password"])
    pool_id = stack.outputs(target)["user_pool_id"]
    cognito = stack.client(target, "cognito-idp")
    for persona in seed["personas"]:
        upsert_user(cognito, pool_id, persona, password)
    logins = {"password": password, "personas": seed["personas"]}
    stack.personas_file(target).write_text(json.dumps(logins, indent=2))
    return logins


def persona_password(target: str, demo_password: str) -> str:
    if target == "localstack":
        return demo_password
    if stack.personas_file(target).exists():
        return stack.load_personas(target)["password"]
    return f"Sl-{secrets.token_urlsafe(12)}9a"


def upsert_user(cognito, pool_id: str, persona: dict, password: str) -> None:
    attributes = [
        {"Name": "name", "Value": persona["name"]},
        {"Name": "email", "Value": persona["username"]},
        {"Name": "email_verified", "Value": "true"},
    ]
    if persona.get("customer_id"):
        attributes.append({"Name": "custom:customer_id", "Value": persona["customer_id"]})
    try:
        cognito.admin_create_user(
            UserPoolId=pool_id,
            Username=persona["username"],
            UserAttributes=attributes,
            MessageAction="SUPPRESS",
        )
    except cognito.exceptions.UsernameExistsException:
        cognito.admin_update_user_attributes(
            UserPoolId=pool_id, Username=persona["username"], UserAttributes=attributes
        )
    cognito.admin_set_user_password(
        UserPoolId=pool_id, Username=persona["username"], Password=password, Permanent=True
    )
    cognito.admin_add_user_to_group(
        UserPoolId=pool_id, Username=persona["username"], GroupName=persona["group"]
    )


def customer_item(customer: dict, now: datetime) -> dict:
    row = {k: v for k, v in customer.items() if k != "created_days_ago"}
    row["created_at"] = to_iso(now - timedelta(days=float(customer["created_days_ago"])))
    return row


def order_item(order: dict, now: datetime) -> dict:
    timestamps = {
        "placed_days_ago": "placed_at",
        "shipped_days_ago": "shipped_at",
        "delivered_days_ago": "delivered_at",
    }
    row = {k: v for k, v in order.items() if k not in timestamps and k != "eta_days_from_now"}
    for field, name in timestamps.items():
        if field in order:
            row[name] = to_iso(now - timedelta(days=float(order[field])))
    if "eta_days_from_now" in order:
        eta = now + timedelta(days=float(order["eta_days_from_now"]))
        row["estimated_delivery"] = eta.date().isoformat()
    row["shipping_address"] = customer_address(order["customer_id"])
    row["tracking_events"] = tracking_events(order, now)
    return row


def tracking_events(order: dict, now: datetime) -> list[dict]:
    steps = [
        ("placed_days_ago", "Order placed"),
        ("shipped_days_ago", "Shipped"),
        ("delivered_days_ago", "Delivered"),
    ]
    events = [
        {"at": to_iso(now - timedelta(days=float(order[field]))), "event": text}
        for field, text in steps
        if field in order
    ]
    if order["status"] == "OUT_FOR_DELIVERY":
        events.append({"at": to_iso(now - timedelta(hours=3)), "event": "Out for delivery"})
    return events


def seller_case_item(case: dict, now: datetime) -> dict:
    row = {k: v for k, v in case.items() if not k.endswith("_hours_ago")}
    row["opened_at"] = to_iso(now - timedelta(hours=float(case["opened_hours_ago"])))
    if "last_seller_response_hours_ago" in case:
        hours = case["last_seller_response_hours_ago"]
        row["last_seller_response_at"] = to_iso(now - timedelta(hours=float(hours)))
    return row


def customer_address(customer_id: str) -> dict:
    return next(c["address"] for c in read("customers.json") if c["customer_id"] == customer_id)


def read(name: str):
    return json.loads(Path(SEED_DIR / name).read_text(), parse_float=Decimal)


def print_summary(target: str, logins: dict) -> None:
    outputs = stack.outputs(target)
    print(f"Web app:  {outputs.get('site_url', '(run make web)')}")
    print(f"API:      {outputs.get('api_url')}")
    print(f"Password for every persona: {logins['password']}")
    for persona in logins["personas"]:
        print(f"  {persona['group']:<9} {persona['username']:<28} {persona['name']}")
    print(f"Saved to {stack.personas_file(target).name} (git-ignored).")


if __name__ == "__main__":
    main()
