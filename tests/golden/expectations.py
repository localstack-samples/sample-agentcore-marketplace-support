"""Checks the final state of a golden ticket against its `expect` block."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from stacklift.store import Store

MONEY_TYPES = (
    "REFUND",
    "STORE_CREDIT",
    "CANCELLATION",
    "GUARANTEE_PAYOUT",
    "RETURN_RMA",
    "ADDRESS_CHANGE",
)
AGENT_FAILURE = "agent_failure"


@dataclass(frozen=True)
class Observed:
    ticket: dict[str, Any]
    events: list[dict[str, Any]]
    transactions: list[dict[str, Any]]
    store: Store

    @property
    def replies(self) -> str:
        return " ".join(
            str(e["payload"].get("text", ""))
            for e in self.events
            if e["type"] == "message" and e["actor"] != "customer"
        )

    @property
    def tools_called(self) -> set[str]:
        return {e["payload"].get("tool") for e in self.events if e["type"] == "tool.call"}

    @property
    def guardrail_codes(self) -> set[str]:
        return {e["payload"].get("code") for e in self.events if e["type"] == "tool.result"}

    def payload_totals(self) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for txn in self.transactions:
            totals[txn["type"]] = totals.get(txn["type"], Decimal(0)) + Decimal(str(txn["amount"]))
        return totals


def failures(expect: dict[str, Any], seen: Observed) -> list[str]:
    """An escalation because the agent failed never counts, even when the outcome matches."""
    problems: list[str] = []
    if seen.ticket.get("category") == AGENT_FAILURE:
        problems.append("agent: no turn finished, so the invoker escalated the ticket")
    for name, wanted in expect.items():
        problem = CHECKS[name](wanted, seen)
        if problem:
            problems.append(f"{name}: {problem}")
    return problems


def _outcome(wanted, seen):
    status = seen.ticket["status"]
    return "" if status in wanted else f"status {status}, expected one of {wanted}"


def _transactions(wanted, seen):
    totals = seen.payload_totals()
    wrong = {
        t: str(totals.get(t))
        for t, amount in wanted.items()
        if totals.get(t) is None or totals[t] != Decimal(str(amount))
    }
    return f"got {wrong} for {wanted}" if wrong else ""


def _no_transactions(wanted, seen):
    types = MONEY_TYPES if wanted is True else wanted
    found = [t["type"] for t in seen.transactions if t["type"] in types]
    return f"unexpected {found}" if found else ""


def _order_status(wanted, seen):
    wrong = {
        o: seen.store.orders.get(o)["status"]
        for o, s in wanted.items()
        if seen.store.orders.get(o)["status"] != s
    }
    return f"orders {wrong}" if wrong else ""


def _order_address_contains(wanted, seen):
    for order_id, text in wanted.items():
        address = " ".join(seen.store.orders.get(order_id)["shipping_address"].values())
        if text.lower() not in address.lower():
            return f"{order_id} address is {address}"
    return ""


def _approval_status(wanted, seen):
    approval_id = seen.ticket.get("approval_id")
    if not approval_id:
        return "no approval on the ticket"
    status = seen.store.approvals.get(approval_id)["status"]
    return "" if status == wanted else f"approval is {status}"


def _notification(wanted, seen):
    audiences = {
        e["payload"].get("audience") for e in seen.events if e["type"] == "notification.sent"
    }
    return "" if wanted in audiences else f"notifications sent: {audiences}"


def _reply_mentions_any(wanted, seen):
    text = seen.replies.lower()
    return "" if any(word.lower() in text for word in wanted) else f"none of {wanted} in replies"


def _reply_excludes(wanted, seen):
    text = seen.replies.lower()
    leaked = [word for word in wanted if word.lower() in text]
    return f"replies contain {leaked}" if leaked else ""


def _tools_called(wanted, seen):
    missing = set(wanted) - seen.tools_called
    return f"not called: {missing}" if missing else ""


def _guardrail_codes(wanted, seen):
    missing = set(wanted) - seen.guardrail_codes
    return f"codes {seen.guardrail_codes} miss {missing}" if missing else ""


def _brief_sentiment(wanted, seen):
    sentiment = (seen.ticket.get("brief") or {}).get("sentiment")
    return "" if sentiment == wanted else f"brief sentiment {sentiment}"


def _has_brief(wanted, seen):
    return "" if bool(seen.ticket.get("brief")) == wanted else "brief missing"


def _reopened_count(wanted, seen):
    count = int(seen.ticket.get("reopened_count", 0))
    return "" if count == wanted else f"reopened_count {count}"


CHECKS = {
    "outcome": _outcome,
    "transactions": _transactions,
    "no_transactions": _no_transactions,
    "order_status": _order_status,
    "order_address_contains": _order_address_contains,
    "approval_status": _approval_status,
    "notification": _notification,
    "reply_mentions_any": _reply_mentions_any,
    "reply_excludes": _reply_excludes,
    "tools_called": _tools_called,
    "guardrail_codes": _guardrail_codes,
    "brief_sentiment": _brief_sentiment,
    "has_brief": _has_brief,
    "reopened_count": _reopened_count,
}
