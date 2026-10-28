"""Buyer guarantee tools for orders that a third-party seller fulfils."""

from decimal import Decimal
from typing import Any

from stacklift.clock import from_iso, hours_between
from stacklift.envelope import Status, ToolResult, escalate, not_allowed, ok
from stacklift.jsonutil import plain
from stacklift.tools.approvals import consume_approval, ensure_not_flagged, request_approval
from stacklift.tools.args import ToolArgs
from stacklift.tools.context import ToolContext, order_total

CLAIM_TYPES = ("NOT_DELIVERED", "NOT_AS_DESCRIBED")


def check_guarantee_eligibility(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    eligibility = _eligibility(ctx, order, args.choice("claim_type", CLAIM_TYPES))
    return ok(eligibility, "The order qualifies for a buyer guarantee claim.")


def file_guarantee_claim(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    claim_type = args.choice("claim_type", CLAIM_TYPES)
    amount = args.amount("amount")
    approval_id = args.optional_text("approval_id")
    ensure_not_flagged(ctx)
    _eligibility(ctx, order, claim_type)
    _ensure_claimable(ctx, order, amount)
    if approval_id:
        consume_approval(ctx, approval_id, order, "GUARANTEE_CLAIM", amount)
    elif amount > ctx.rules.guarantee_auto_approve_limit_usd:
        return request_approval(ctx, order, "GUARANTEE_CLAIM", amount, claim_type)
    txn = ctx.record(
        "GUARANTEE_PAYOUT",
        order["order_id"],
        amount,
        claim_type=claim_type,
        approval_id=approval_id,
    )
    return ok(
        {"txn_id": txn["txn_id"], "amount": plain(amount), "claim_type": claim_type},
        f"Guarantee claim approved. ${amount} goes back to the customer.",
        Status.APPROVED,
    )


def _eligibility(ctx: ToolContext, order: dict[str, Any], claim_type: str) -> dict[str, Any]:
    seller = ctx.store.sellers.get(order["seller_id"])
    if seller["fulfillment"] != "SELLER":
        raise not_allowed(
            "MARKETPLACE_FULFILLED",
            "StackLift fulfilled this order, so use the return and refund tools instead.",
        )
    age_days = (ctx.now - from_iso(order["placed_at"])).days
    if age_days > ctx.rules.guarantee_claim_window_days:
        raise not_allowed("CLAIM_WINDOW_CLOSED", "The claim window for this order has closed.")
    silent_hours = _seller_silence_hours(ctx, order)
    if silent_hours <= ctx.rules.guarantee_seller_sla_hours:
        raise escalate(
            "SELLER_DISPUTE_OPEN",
            "The seller is still inside its response time, so staff must handle this dispute.",
        )
    return plain(
        {
            "eligible": True,
            "claim_type": claim_type,
            "max_amount": order_total(order),
            "seller_silent_hours": round(silent_hours),
        }
    )


def _seller_silence_hours(ctx: ToolContext, order: dict[str, Any]) -> float:
    open_cases = [
        c for c in ctx.store.seller_cases.for_order(order["order_id"]) if c["status"] == "OPEN"
    ]
    if not open_cases:
        raise not_allowed(
            "NO_SELLER_CASE",
            "The customer must contact the seller first. A claim needs an open seller case.",
        )
    case = open_cases[0]
    last_contact = case.get("last_seller_response_at") or case["opened_at"]
    return hours_between(from_iso(last_contact), ctx.now)


def _ensure_claimable(ctx: ToolContext, order: dict[str, Any], amount: Decimal) -> None:
    entries = ctx.store.ledger.for_order(order["order_id"])
    if any(entry["type"] == "GUARANTEE_PAYOUT" for entry in entries):
        raise not_allowed("ALREADY_CLAIMED", "A guarantee claim was already paid for this order.")
    remaining = order_total(order) - ctx.refunded_so_far(order["order_id"])
    if amount > remaining:
        raise not_allowed(
            "EXCEEDS_REFUNDABLE",
            f"Only ${remaining} of this order can still be paid out.",
            {"refundable": plain(remaining)},
        )
