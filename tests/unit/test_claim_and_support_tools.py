from datetime import timedelta
from decimal import Decimal

import pytest

from conftest import NOW, item
from stacklift.clock import to_iso
from stacklift.envelope import ToolRefusal
from stacklift.tools.args import ToolArgs
from stacklift.tools.claims import check_guarantee_eligibility, file_guarantee_claim
from stacklift.tools.support import get_support_context


def refusal(call) -> tuple[str, str]:
    with pytest.raises(ToolRefusal) as caught:
        call()
    return caught.value.result.status.value, caught.value.result.code


def seller_order(world, price="60.00", silent_hours=72):
    world.order("O-1", seller_id="S-3P", status="SHIPPED", items=[item("I-1", Decimal(price))])
    world.store.seller_cases.put(
        {
            "case_id": "SC-1",
            "order_id": "O-1",
            "status": "OPEN",
            "opened_at": to_iso(NOW - timedelta(hours=silent_hours)),
        }
    )


def claim(amount, **extra) -> ToolArgs:
    return ToolArgs({"order_id": "O-1", "claim_type": "NOT_DELIVERED", "amount": amount, **extra})


def test_small_claim_is_paid_when_the_seller_is_silent(world):
    seller_order(world)
    result = file_guarantee_claim(world.context(world.ticket()), claim(60))
    assert result.status.value == "APPROVED"
    assert world.store.ledger.for_order("O-1")[0]["type"] == "GUARANTEE_PAYOUT"


def test_large_claim_needs_approval(world):
    seller_order(world, price="900.00")
    result = file_guarantee_claim(world.context(world.ticket()), claim(900))
    assert (result.status.value, result.code) == ("REQUIRES_APPROVAL", "GUARANTEE_LIMIT")


def test_seller_inside_its_response_time_means_escalation(world):
    seller_order(world, silent_hours=10)
    args = ToolArgs({"order_id": "O-1", "claim_type": "NOT_DELIVERED"})
    ctx = world.context(world.ticket())
    assert refusal(lambda: check_guarantee_eligibility(ctx, args)) == (
        "ESCALATE_REQUIRED",
        "SELLER_DISPUTE_OPEN",
    )


def test_marketplace_orders_use_returns_instead(world):
    world.order("O-1")
    args = ToolArgs({"order_id": "O-1", "claim_type": "NOT_AS_DESCRIBED"})
    ctx = world.context(world.ticket())
    assert refusal(lambda: check_guarantee_eligibility(ctx, args))[1] == "MARKETPLACE_FULFILLED"


def test_a_claim_needs_an_open_seller_case(world):
    world.order("O-1", seller_id="S-3P")
    args = ToolArgs({"order_id": "O-1", "claim_type": "NOT_DELIVERED"})
    ctx = world.context(world.ticket())
    assert refusal(lambda: check_guarantee_eligibility(ctx, args))[1] == "NO_SELLER_CASE"


def test_support_context_escalates_on_the_third_contact(world):
    world.order("O-1")
    for n in range(2):
        world.ticket(
            f"T-old-{n}",
            order_id="O-1",
            status="RESOLVED",
            created_at=to_iso(NOW - timedelta(days=3)),
        )
    ctx = world.context(world.ticket("T-3", order_id="O-1"))
    assert refusal(lambda: get_support_context(ctx, ToolArgs({}))) == (
        "ESCALATE_REQUIRED",
        "REPEAT_CONTACT",
    )


def test_support_context_ignores_contacts_outside_the_window(world):
    world.order("O-1")
    for n in range(2):
        world.ticket(f"T-old-{n}", order_id="O-1", created_at=to_iso(NOW - timedelta(days=30)))
    result = get_support_context(world.context(world.ticket("T-3", order_id="O-1")), ToolArgs({}))
    assert result.data["contacts_about_order"] == 1
    assert result.data["customer_first_name"] == "Asha"
