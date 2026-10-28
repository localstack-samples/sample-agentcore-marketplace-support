"""Everything a tool needs for one call, bound to the ticket the agent is working on."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from stacklift.clock import to_iso
from stacklift.envelope import not_allowed, not_found
from stacklift.rules import BusinessRules
from stacklift.store import RecordNotFound, Store
from stacklift.tickets import TicketStatus

MONEY_OUT = ("REFUND", "STORE_CREDIT", "CANCELLATION", "GUARANTEE_PAYOUT")
READ_ONLY_STATUSES = frozenset(
    {
        TicketStatus.NEW,
        TicketStatus.AGENT_WORKING,
        TicketStatus.AWAITING_CUSTOMER,
        TicketStatus.ESCALATED,
        TicketStatus.HUMAN_HANDLING,
    }
)
MUTATING_STATUSES = frozenset({TicketStatus.AGENT_WORKING})


@dataclass(frozen=True)
class ToolContext:
    store: Store
    rules: BusinessRules
    now: datetime
    ticket: dict[str, Any]
    customer: dict[str, Any]
    save_label: Callable[[str, str], str]

    @property
    def customer_id(self) -> str:
        return self.ticket["customer_id"]

    @property
    def is_flagged(self) -> bool:
        return "fraud_review" in self.customer.get("flags", [])

    def owned_order(self, order_id: str) -> dict[str, Any]:
        try:
            order = self.store.orders.get(order_id)
        except RecordNotFound:
            raise not_found(f"order {order_id}") from None
        if order["customer_id"] != self.customer_id:
            raise not_found(f"order {order_id}")
        return order

    def refunded_so_far(self, order_id: str) -> Decimal:
        entries = self.store.ledger.for_order(order_id)
        return sum((e["amount"] for e in entries if e["type"] in MONEY_OUT), Decimal("0"))

    def record(self, txn_type: str, order_id: str, amount: Decimal, **details) -> dict[str, Any]:
        entry = {
            "ticket_id": self.ticket["ticket_id"],
            "order_id": order_id,
            "type": txn_type,
            "amount": amount,
            **{name: value for name, value in details.items() if value},
        }
        return self.store.ledger.record(entry)

    def timestamp(self) -> str:
        return to_iso(self.now)


def bind_ticket(store: Store, ticket_id: str, read_only: bool) -> tuple[dict, dict]:
    """Load the ticket and its customer, and refuse if the ticket is not open to the agent."""
    try:
        ticket = store.tickets.get(ticket_id)
    except RecordNotFound:
        raise not_found("ticket") from None
    allowed = READ_ONLY_STATUSES if read_only else MUTATING_STATUSES
    if ticket["status"] not in allowed:
        raise not_allowed("TICKET_NOT_ACTIVE", f"The ticket is {ticket['status']}.")
    return ticket, store.customers.get(ticket["customer_id"])


def order_total(order: dict[str, Any]) -> Decimal:
    return sum((item["price"] * item["qty"] for item in order["items"]), Decimal("0"))
