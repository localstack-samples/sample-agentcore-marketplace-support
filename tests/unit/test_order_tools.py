import pytest

from stacklift.envelope import ToolRefusal
from stacklift.tools.args import ToolArgs
from stacklift.tools.orders import (
    cancel_order,
    get_customer_orders,
    get_order,
    update_shipping_address,
)


def refusal(call) -> tuple[str, str]:
    with pytest.raises(ToolRefusal) as caught:
        call()
    return caught.value.result.status.value, caught.value.result.code


def test_lists_only_the_ticket_customers_orders(world):
    world.order("O-1")
    world.order("O-2", customer_id="C-2")
    result = get_customer_orders(world.context(world.ticket()), ToolArgs({}))
    assert [o["order_id"] for o in result.data["orders"]] == ["O-1"]


def test_another_customers_order_is_not_found(world):
    world.order("O-2", customer_id="C-2")
    ctx = world.context(world.ticket())
    assert refusal(lambda: get_order(ctx, ToolArgs({"order_id": "O-2"}))) == ("NOT_FOUND", "")


def test_order_details_hide_the_customer_id_and_show_the_seller(world):
    world.order("O-1")
    order = get_order(world.context(world.ticket()), ToolArgs({"order_id": "O-1"})).data["order"]
    assert "customer_id" not in order
    assert order["seller"]["fulfillment"] == "MARKETPLACE"
    assert order["total"] == 45


def test_cancels_a_packing_order_and_records_the_refund(world):
    world.order("O-1", status="PACKING")
    ctx = world.context(world.ticket())
    result = cancel_order(ctx, ToolArgs({"order_id": "O-1", "reason": "changed my mind"}))
    assert result.status.value == "OK"
    assert world.store.orders.get("O-1")["status"] == "CANCELLED"
    [entry] = world.store.ledger.for_order("O-1")
    assert (entry["type"], entry["amount"]) == ("CANCELLATION", 45)


def test_shipped_orders_cannot_be_cancelled(world):
    world.order("O-1", status="SHIPPED")
    ctx = world.context(world.ticket())
    args = ToolArgs({"order_id": "O-1", "reason": "late"})
    assert refusal(lambda: cancel_order(ctx, args)) == ("NOT_ALLOWED", "ALREADY_SHIPPED")
    assert world.store.ledger.for_order("O-1") == []


def test_updates_the_address_of_a_placed_order(world):
    world.order("O-1", status="PLACED")
    address = {"line1": "9 Oak Ave", "city": "Denver", "postal_code": "80202", "country": "US"}
    ctx = world.context(world.ticket())
    update_shipping_address(ctx, ToolArgs({"order_id": "O-1", "address": address}))
    assert world.store.orders.get("O-1")["shipping_address"] == address
    assert world.store.ledger.for_order("O-1")[0]["type"] == "ADDRESS_CHANGE"


def test_rejects_an_incomplete_address(world):
    world.order("O-1", status="PLACED")
    ctx = world.context(world.ticket())
    args = ToolArgs({"order_id": "O-1", "address": {"line1": "9 Oak Ave"}})
    assert refusal(lambda: update_shipping_address(ctx, args)) == ("NOT_ALLOWED", "INVALID_ADDRESS")
