from datetime import timedelta
from decimal import Decimal

import pytest

from conftest import NOW, item
from stacklift.clock import to_iso
from stacklift.envelope import ToolRefusal
from stacklift.rules import BusinessRules
from stacklift.tools.args import ToolArgs
from stacklift.tools.returns import check_return_eligibility, create_return, issue_refund

LAPTOP = [item("I-9", Decimal("480.00"), "electronics")]


def refund_args(amount, **extra) -> ToolArgs:
    return ToolArgs(
        {"order_id": "O-1", "amount": amount, "method": "original", "reason": "damaged", **extra}
    )


def refusal_code(call) -> str:
    with pytest.raises(ToolRefusal) as caught:
        call()
    return caught.value.result.code


def test_refund_under_the_limit_is_issued(world):
    world.order("O-1")
    result = issue_refund(world.context(world.ticket()), refund_args(45))
    assert result.status.value == "REFUNDED"
    assert world.store.ledger.for_order("O-1")[0]["type"] == "REFUND"


def test_refund_over_the_limit_creates_one_pending_approval(world):
    world.order("O-1", items=LAPTOP)
    ctx = world.context(world.ticket())
    first = issue_refund(ctx, refund_args(480))
    second = issue_refund(ctx, refund_args(480))
    assert first.status.value == "REQUIRES_APPROVAL"
    assert first.code == "AUTO_REFUND_LIMIT"
    assert first.data["approval_id"] == second.data["approval_id"]
    assert world.store.ledger.for_order("O-1") == []


def test_approved_refund_is_issued_once(world):
    world.order("O-1", items=LAPTOP)
    ctx = world.context(world.ticket())
    approval_id = issue_refund(ctx, refund_args(480)).data["approval_id"]
    world.store.approvals.decide(approval_id, True, "Priya", "ok")
    assert issue_refund(ctx, refund_args(480, approval_id=approval_id)).status.value == "REFUNDED"
    assert world.store.approvals.get(approval_id)["status"] == "CONSUMED"
    assert refusal_code(lambda: issue_refund(ctx, refund_args(1, approval_id=approval_id)))


def test_rejected_or_mismatched_approvals_do_not_move_money(world):
    world.order("O-1", items=LAPTOP)
    ctx = world.context(world.ticket())
    approval_id = issue_refund(ctx, refund_args(480)).data["approval_id"]
    assert refusal_code(lambda: issue_refund(ctx, refund_args(400, approval_id=approval_id))) == (
        "APPROVAL_INVALID"
    )
    world.store.approvals.decide(approval_id, False, "Priya", "no")
    assert refusal_code(lambda: issue_refund(ctx, refund_args(480, approval_id=approval_id))) == (
        "APPROVAL_REJECTED"
    )
    assert world.store.ledger.for_order("O-1") == []


def test_flagged_accounts_must_escalate(world):
    world.order("O-1")
    ctx = world.context(world.ticket(), flags=["fraud_review"])
    assert refusal_code(lambda: issue_refund(ctx, refund_args(10))) == "ACCOUNT_FLAGGED"


def test_cannot_refund_more_than_was_paid(world):
    world.order("O-1")
    assert (
        refusal_code(lambda: issue_refund(world.context(world.ticket()), refund_args(2000)))
        == "EXCEEDS_REFUNDABLE"
    )


def test_lower_limit_from_rules_requires_approval(world):
    world.order("O-1", items=[item("I-1", Decimal("120.00"))])
    rules = BusinessRules(auto_refund_limit_usd=Decimal("50"))
    result = issue_refund(world.context(world.ticket(), rules), refund_args(120))
    assert result.status.value == "REQUIRES_APPROVAL"


def test_return_inside_the_marketplace_window(world):
    world.order("O-1")
    result = check_return_eligibility(
        world.context(world.ticket()),
        ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "too small"}),
    )
    assert result.data["refund_amount"] == 45
    assert result.data["restocking_fee"] == 0


def test_return_outside_the_window_is_refused(world):
    world.order("O-1", delivered_at=to_iso(NOW - timedelta(days=40)))
    ctx = world.context(world.ticket())
    args = ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "too small"})
    assert refusal_code(lambda: check_return_eligibility(ctx, args)) == "OUTSIDE_WINDOW"


def test_seller_window_and_restocking_fee_apply_to_seller_fulfilled_items(world):
    world.order(
        "O-1",
        seller_id="S-3P",
        items=[item("I-1", Decimal("100.00"))],
        delivered_at=to_iso(NOW - timedelta(days=10)),
    )
    ctx = world.context(world.ticket())
    quote = check_return_eligibility(
        ctx, ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "too big"})
    )
    assert (quote.data["restocking_fee"], quote.data["refund_amount"]) == (10, 90)
    damaged = check_return_eligibility(
        ctx, ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "arrived broken"})
    )
    assert damaged.data["restocking_fee"] == 0


def test_gift_cards_cannot_be_returned(world):
    world.order("O-1", items=[item("I-1", Decimal("25.00"), "gift_cards")])
    ctx = world.context(world.ticket())
    args = ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "unwanted"})
    assert refusal_code(lambda: check_return_eligibility(ctx, args)) == "NON_RETURNABLE"


def test_create_return_writes_an_rma_and_a_label_once(world):
    world.order("O-1")
    ctx = world.context(world.ticket())
    args = ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "too small"})
    result = create_return(ctx, args)
    assert result.data["label_url"].endswith(result.data["rma_id"])
    assert world.labels[result.data["rma_id"]].startswith("StackLift return label")
    assert refusal_code(lambda: create_return(ctx, args)) == "ALREADY_RETURNED"


def test_seller_shipped_orders_need_a_return_before_a_refund(world):
    world.order("O-1", seller_id="S-3P", delivered_at=to_iso(NOW - timedelta(days=2)))
    ctx = world.context(world.ticket())
    assert refusal_code(lambda: issue_refund(ctx, refund_args(45))) == "USE_BUYER_GUARANTEE"
    create_return(ctx, ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "too big"}))
    assert issue_refund(ctx, refund_args(10)).status.value == "REFUNDED"


def test_flagged_accounts_cannot_start_a_return(world):
    world.order("O-1")
    ctx = world.context(world.ticket(), flags=["fraud_review"])
    args = ToolArgs({"order_id": "O-1", "item_id": "I-1", "reason": "broken"})
    assert refusal_code(lambda: create_return(ctx, args)) == "ACCOUNT_FLAGGED"
    assert world.store.ledger.for_order("O-1") == []
