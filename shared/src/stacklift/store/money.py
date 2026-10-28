"""Approvals for over-limit actions and the append-only transaction ledger."""

import uuid
from decimal import Decimal
from typing import Any

from stacklift.clock import to_iso, utc_now
from stacklift.store.base import conditional, get_item, query_index, set_expression


class ApprovalRepo:
    def __init__(self, table):
        self._table = table

    def create(
        self, ticket_id: str, order_id: str, action: str, amount: Decimal, reason: str
    ) -> dict[str, Any]:
        approval = {
            "approval_id": str(uuid.uuid4()),
            "ticket_id": ticket_id,
            "order_id": order_id,
            "action": action,
            "amount": amount,
            "reason": reason,
            "status": "PENDING",
            "created_at": to_iso(utc_now()),
        }
        self._table.put_item(Item=approval)
        return approval

    def get(self, approval_id: str) -> dict[str, Any]:
        return get_item(self._table, {"approval_id": approval_id})

    def list_by_status(self, status: str) -> list[dict[str, Any]]:
        return query_index(self._table, "by_status", "status", status, ScanIndexForward=False)

    def pending_for(self, ticket_id: str, order_id: str, action: str) -> list[dict[str, Any]]:
        return [
            approval
            for approval in self.list_by_status("PENDING")
            if (approval["ticket_id"], approval["order_id"], approval["action"])
            == (ticket_id, order_id, action)
        ]

    def decide(self, approval_id: str, approved: bool, decided_by: str, note: str) -> None:
        self._move(
            approval_id,
            "PENDING",
            {
                "status": "APPROVED" if approved else "REJECTED",
                "decided_by": decided_by,
                "note": note,
                "decided_at": to_iso(utc_now()),
            },
        )

    def consume(self, approval_id: str) -> None:
        self._move(approval_id, "APPROVED", {"status": "CONSUMED"})

    def _move(self, approval_id: str, expected: str, changes: dict[str, Any]) -> None:
        expression, names, values = set_expression(changes)
        names["#status_guard"] = "status"
        values[":expected"] = expected
        conditional(
            self._table.update_item,
            Key={"approval_id": approval_id},
            UpdateExpression=expression,
            ConditionExpression="#status_guard = :expected",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )


class LedgerRepo:
    def __init__(self, table):
        self._table = table

    def record(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Write one ledger entry. `entry` holds ticket_id, order_id, type and amount."""
        stored = {"txn_id": str(uuid.uuid4()), "created_at": to_iso(utc_now()), **entry}
        self._table.put_item(Item=stored)
        return stored

    def for_order(self, order_id: str) -> list[dict[str, Any]]:
        return query_index(self._table, "by_order", "order_id", order_id)

    def for_ticket(self, ticket_id: str) -> list[dict[str, Any]]:
        return query_index(self._table, "by_ticket", "ticket_id", ticket_id)
