"""Staff approval for actions above an automatic limit.

A tool asks for approval once, staff decide in the console, and the agent then
calls the same tool again with the approval_id. The approval is consumed on use.
"""

from decimal import Decimal
from typing import Any

from stacklift.envelope import ToolRefusal, ToolResult, escalate, not_allowed, requires_approval
from stacklift.store import RecordNotFound, StaleWrite
from stacklift.tools.context import ToolContext


def ensure_not_flagged(ctx: ToolContext) -> None:
    if ctx.is_flagged:
        raise escalate(
            "ACCOUNT_FLAGGED", "This account needs a review by staff before any money moves."
        )


def request_approval(
    ctx: ToolContext, order: dict[str, Any], action: str, amount: Decimal, reason: str
) -> ToolResult:
    existing = ctx.store.approvals.pending_for(ctx.ticket["ticket_id"], order["order_id"], action)
    approval = existing[0] if existing else _create(ctx, order, action, amount, reason)
    return requires_approval(
        "AUTO_REFUND_LIMIT" if action == "REFUND" else "GUARANTEE_LIMIT",
        approval["approval_id"],
        "This amount needs staff approval. Tell the customer that staff will review it, "
        "and finish the turn with outcome PENDING_APPROVAL and this approval_id.",
    )


def consume_approval(
    ctx: ToolContext, approval_id: str, order: dict[str, Any], action: str, amount: Decimal
) -> None:
    approval = _matching_approval(ctx, approval_id, order, action, amount)
    if approval["status"] == "PENDING":
        raise ToolRefusal(
            requires_approval(
                "APPROVAL_PENDING", approval_id, "Staff have not decided on this approval yet."
            )
        )
    if approval["status"] == "REJECTED":
        raise not_allowed("APPROVAL_REJECTED", "Staff rejected this request. Do not retry it.")
    try:
        ctx.store.approvals.consume(approval_id)
    except StaleWrite:
        raise not_allowed("APPROVAL_USED", "This approval was already used.") from None


def _matching_approval(
    ctx: ToolContext, approval_id: str, order: dict[str, Any], action: str, amount: Decimal
) -> dict[str, Any]:
    try:
        approval = ctx.store.approvals.get(approval_id)
    except RecordNotFound:
        raise not_allowed("APPROVAL_INVALID", "No approval exists with this id.") from None
    expected = (ctx.ticket["ticket_id"], order["order_id"], action, amount)
    actual = (approval["ticket_id"], approval["order_id"], approval["action"], approval["amount"])
    if actual != expected:
        raise not_allowed(
            "APPROVAL_INVALID", "This approval is for a different ticket, order, action or amount."
        )
    return approval


def _create(
    ctx: ToolContext, order: dict[str, Any], action: str, amount: Decimal, reason: str
) -> dict[str, Any]:
    return ctx.store.approvals.create(
        ctx.ticket["ticket_id"], order["order_id"], action, amount, reason
    )
