"""Order tools: look up orders, cancel them and change the delivery address."""

from typing import Any

from stacklift.envelope import ToolResult, not_allowed, ok
from stacklift.jsonutil import plain
from stacklift.tools.args import ToolArgs
from stacklift.tools.context import ToolContext, order_total

CHANGEABLE = frozenset({"PLACED", "PACKING"})
ADDRESS_REQUIRED = ("line1", "city", "postal_code", "country")
ADDRESS_FIELDS = ("name", "line1", "line2", "city", "state", "postal_code", "country")


def get_customer_orders(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    wanted = args.optional_text("status_filter").upper()
    orders = [
        order
        for order in ctx.store.orders.list_for_customer(ctx.customer_id)
        if not wanted or order["status"] == wanted
    ]
    return ok({"orders": [_summary(order) for order in orders]}, f"{len(orders)} orders found.")


def get_order(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    seller = ctx.store.sellers.get(order["seller_id"])
    return ok({"order": _details(order, seller)}, "Order details, including tracking.")


def cancel_order(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    reason = args.text("reason")
    _ensure_changeable(order, "cancelled")
    ctx.store.orders.update_if_status(
        order["order_id"], CHANGEABLE, {"status": "CANCELLED", "cancelled_at": ctx.timestamp()}
    )
    amount = order_total(order)
    txn = ctx.record("CANCELLATION", order["order_id"], amount, reason=reason)
    return ok(
        {"order_id": order["order_id"], "refund_amount": plain(amount), "txn_id": txn["txn_id"]},
        "Order cancelled. The full amount goes back to the original payment method.",
    )


def update_shipping_address(ctx: ToolContext, args: ToolArgs) -> ToolResult:
    order = ctx.owned_order(args.text("order_id"))
    address = _clean_address(args.mapping("address"))
    _ensure_changeable(order, "changed")
    ctx.store.orders.update_if_status(order["order_id"], CHANGEABLE, {"shipping_address": address})
    txn = ctx.record("ADDRESS_CHANGE", order["order_id"], 0, address=address)
    return ok(
        {"order_id": order["order_id"], "shipping_address": address, "txn_id": txn["txn_id"]},
        "Shipping address updated.",
    )


def _ensure_changeable(order: dict[str, Any], verb: str) -> None:
    if order["status"] not in CHANGEABLE:
        raise not_allowed(
            "ALREADY_SHIPPED" if order["status"] != "CANCELLED" else "ALREADY_CANCELLED",
            f"The order is {order['status']}, so it can no longer be {verb}.",
            {"status": order["status"]},
        )


def _clean_address(address: dict[str, Any]) -> dict[str, str]:
    cleaned = {
        name: str(address[name]).strip()
        for name in ADDRESS_FIELDS
        if str(address.get(name, "")).strip()
    }
    missing = [name for name in ADDRESS_REQUIRED if name not in cleaned]
    if missing:
        raise not_allowed(
            "INVALID_ADDRESS",
            f"The address is missing: {', '.join(missing)}.",
            {"missing": missing},
        )
    return cleaned


def _summary(order: dict[str, Any]) -> dict[str, Any]:
    return plain(
        {
            "order_id": order["order_id"],
            "status": order["status"],
            "placed_at": order["placed_at"],
            "items": [item["title"] for item in order["items"]],
            "total": order_total(order),
        }
    )


def _details(order: dict[str, Any], seller: dict[str, Any]) -> dict[str, Any]:
    visible = {key: value for key, value in order.items() if key != "customer_id"}
    visible["total"] = order_total(order)
    visible["seller"] = {"name": seller["name"], "fulfillment": seller["fulfillment"]}
    return plain(visible)
