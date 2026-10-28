"""Tickets and their append-only event log."""

from typing import Any

from boto3.dynamodb.conditions import Attr, Key

from stacklift.clock import to_iso, utc_now
from stacklift.store.base import conditional, get_item, query_all, query_index, set_expression


class TicketRepo:
    def __init__(self, table):
        self._table = table

    def get(self, ticket_id: str) -> dict[str, Any]:
        return get_item(self._table, {"ticket_id": ticket_id})

    def create(self, ticket: dict[str, Any]) -> None:
        conditional(
            self._table.put_item,
            Item=ticket,
            ConditionExpression=Attr("ticket_id").not_exists(),
        )

    def update(self, ticket_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        expression, names, values = set_expression({**changes, "updated_at": _now()})
        return self._table.update_item(
            Key={"ticket_id": ticket_id},
            UpdateExpression=expression,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )["Attributes"]

    def transition(
        self, ticket_id: str, allowed_from: set[str], changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Apply changes (including a new status) only if the status is still in allowed_from."""
        expression, names, values = set_expression({**changes, "updated_at": _now()})
        names["#status_guard"] = "status"
        guards = {f":from{i}": status for i, status in enumerate(sorted(allowed_from))}
        values.update(guards)
        return conditional(
            self._table.update_item,
            Key={"ticket_id": ticket_id},
            UpdateExpression=expression,
            ConditionExpression=f"#status_guard IN ({', '.join(guards)})",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )["Attributes"]

    def increment(self, ticket_id: str, attribute: str, by: int = 1) -> int:
        result = self._table.update_item(
            Key={"ticket_id": ticket_id},
            UpdateExpression="ADD #counter :by",
            ExpressionAttributeNames={"#counter": attribute},
            ExpressionAttributeValues={":by": by},
            ReturnValues="UPDATED_NEW",
        )
        return int(result["Attributes"][attribute])

    def list_for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        return query_index(
            self._table, "by_customer", "customer_id", customer_id, ScanIndexForward=False
        )

    def list_by_status(self, status: str) -> list[dict[str, Any]]:
        return query_index(self._table, "by_status", "status", status, ScanIndexForward=False)

    def list_for_order_since(self, order_id: str, since_iso: str) -> list[dict[str, Any]]:
        return query_all(
            self._table,
            IndexName="by_order",
            KeyConditionExpression=Key("order_id").eq(order_id) & Key("created_at").gte(since_iso),
        )


class EventRepo:
    def __init__(self, table, tickets: TicketRepo):
        self._table = table
        self._tickets = tickets

    def append(self, ticket_id: str, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not events:
            return []
        last_seq = self._tickets.increment(ticket_id, "event_seq", len(events))
        first_seq = last_seq - len(events) + 1
        stored = [
            {"ticket_id": ticket_id, "seq": first_seq + offset, "ts": _now(), **event}
            for offset, event in enumerate(events)
        ]
        with self._table.batch_writer() as batch:
            for item in stored:
                batch.put_item(Item=item)
        return stored

    def get(self, ticket_id: str, seq: int) -> dict[str, Any]:
        return get_item(self._table, {"ticket_id": ticket_id, "seq": seq})

    def list_after(self, ticket_id: str, after_seq: int) -> list[dict[str, Any]]:
        return query_all(
            self._table,
            KeyConditionExpression=Key("ticket_id").eq(ticket_id) & Key("seq").gt(after_seq),
        )


def _now() -> str:
    return to_iso(utc_now())
