"""Return and refund tools."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from stacklift.clock import from_iso, to_iso
from stacklift.envelope import Status, ToolResult, not_allowed, not_found, ok
from stacklift.jsonutil import money, plain
from stacklift.tools.approvals import consume_approval, ensure_not_flagged, request_approval
from stacklift.tools.args import ToolArgs
from stacklift.tools.context import ToolContext, order_total

DAMAGE_WORDS = ("damag", "defect", "broken", "crack", "faulty", "not as described", "wrong item")
REFUND_METHODS = ("original", "store_credit")


def check_return_eligibility(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    quote = _return_quote(ctx, order, args.text("item_id"), args.text("reason"))
    return ok(quote, "The item can be returned.")


def create_return(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    item_id, reason = args.text("item_id"), args.text("reason")
    ensure_not_flagged(ctx)
    quote = _return_quote(ctx, order, item_id, reason)
    refund = Decimal(str(quote["refund_amount"]))
    rma = ctx.record("RETURN_RMA", order["order_id"], refund, item_id=item_id, reason=reason)
    label_url = ctx.save_label(rma["txn_id"], _label_text(order, item_id, rma["txn_id"]))
    return ok(
        {"rma_id": rma["txn_id"], "label_url": label_url, "refund_amount": quote["refund_amount"]},
        "Return created. Give the customer label_url exactly as written, including everything "
        "after '?'. To refund now, call issue_refund with refund_amount.",
    )


def issue_refund(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    amount = args.amount("amount")
    method = args.choice("method", REFUND_METHODS)
    reason = args.text("reason")
    approval_id = args.optional_text("approval_id")
    ensure_not_flagged(ctx)
    _ensure_marketplace_refund(ctx, order)
    _ensure_refundable(ctx, order, amount)
    if approval_id:
        consume_approval(ctx, approval_id, order, "REFUND", amount)
    elif amount > ctx.rules.auto_refund_limit_usd:
        return request_approval(ctx, order, "REFUND", amount, reason)
    txn_type = "STORE_CREDIT" if method == "store_credit" else "REFUND"
    txn = ctx.record(txn_type, order["order_id"], amount, reason=reason, approval_id=approval_id)
    return ok(
        {"txn_id": txn["txn_id"], "amount": plain(amount), "method": method},
        f"Refund of ${amount} issued.",
        Status.REFUNDED,
    )


def _return_quote(ctx: ToolContext, order: dict[str, Any], item_id: str, reason: str) -> dict:
    item = _find_item(order, item_id)
    if order["status"] != "DELIVERED":
        raise not_allowed("NOT_DELIVERED", f"The order is {order['status']}, not delivered.")
    if item["category"] in ctx.rules.non_returnable_categories:
        raise not_allowed("NON_RETURNABLE", f"Items in '{item['category']}' cannot be returned.")
    _ensure_not_returned(ctx, order["order_id"], item_id)
    seller = ctx.store.sellers.get(order["seller_id"])
    window_ends = from_iso(order["delivered_at"]) + timedelta(days=_window_days(ctx, seller))
    if ctx.now > window_ends:
        raise not_allowed(
            "OUTSIDE_WINDOW", "The return window has closed.", {"window_ends": to_iso(window_ends)}
        )
    fee = _restocking_fee(seller, item, reason)
    price = item["price"] * item["qty"]
    return plain(
        {
            "eligible": True,
            "window_ends": to_iso(window_ends),
            "restocking_fee": fee,
            "refund_amount": price - fee,
        }
    )


def _find_item(order: dict[str, Any], item_id: str) -> dict[str, Any]:
    for item in order["items"]:
        if item["item_id"] == item_id:
            return item
    raise not_found(f"item {item_id} on order {order['order_id']}")


def _ensure_not_returned(ctx: ToolContext, order_id: str, item_id: str) -> None:
    for entry in ctx.store.ledger.for_order(order_id):
        if entry["type"] == "RETURN_RMA" and entry.get("item_id") == item_id:
            raise not_allowed("ALREADY_RETURNED", "A return already exists for this item.")


def _window_days(ctx: ToolContext, seller: dict[str, Any]) -> int:
    if seller["fulfillment"] == "SELLER" and seller.get("return_window_days"):
        return int(seller["return_window_days"])
    return ctx.rules.return_window_days_default


def _restocking_fee(seller: dict[str, Any], item: dict[str, Any], reason: str) -> Decimal:
    damaged = any(word in reason.lower() for word in DAMAGE_WORDS)
    if seller["fulfillment"] != "SELLER" or damaged:
        return Decimal("0")
    percent = Decimal(str(seller.get("restocking_fee_pct", 0)))
    return money(item["price"] * item["qty"] * percent / 100)


def _ensure_marketplace_refund(ctx: ToolContext, order: dict[str, Any]) -> None:
    """Seller-shipped orders are refunded through a return or the buyer guarantee."""
    if ctx.store.sellers.get(order["seller_id"])["fulfillment"] != "SELLER":
        return
    if any(e["type"] == "RETURN_RMA" for e in ctx.store.ledger.for_order(order["order_id"])):
        return
    raise not_allowed(
        "USE_BUYER_GUARANTEE",
        "A third-party seller shipped this order. Create a return first, or use the buyer "
        "guarantee for items that did not arrive or are not as described.",
    )


def _ensure_refundable(ctx: ToolContext, order: dict[str, Any], amount: Decimal) -> None:
    remaining = order_total(order) - ctx.refunded_so_far(order["order_id"])
    if amount > remaining:
        raise not_allowed(
            "EXCEEDS_REFUNDABLE",
            f"Only ${remaining} of this order can still be refunded.",
            {"refundable": plain(remaining)},
        )


def _label_text(order: dict[str, Any], item_id: str, rma_id: str) -> str:
    return f"StackLift return label\nRMA: {rma_id}\nOrder: {order['order_id']}\nItem: {item_id}\n"
