"""Customer portal API: orders, tickets, replies, 'Talk to a human' and ratings."""

import uuid
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from stacklift import events
from stacklift.api.http import ApiError, Request
from stacklift.api.views import customer_ticket, event_view, order_summary
from stacklift.clock import from_iso, to_iso, utc_now
from stacklift.memory_log import MemoryLog
from stacklift.queue import WorkQueue
from stacklift.rules import BusinessRules
from stacklift.store import RecordNotFound, Store
from stacklift.tickets import HUMAN_OWNED, TicketStatus, WorkKind

S = TicketStatus
CAN_ASK_FOR_HUMAN = {S.NEW, S.AWAITING_CUSTOMER, S.PENDING_APPROVAL, S.RESOLVED, S.CLOSED}
CAN_RATE = {S.RESOLVED, S.CLOSED}
HUMAN_NOTICE = "You asked for a person. A support specialist will reply in this conversation."


class CustomerDesk:
    def __init__(
        self, store: Store, queue: WorkQueue, memory: MemoryLog, rules: Callable[[], BusinessRules]
    ):
        self._store = store
        self._queue = queue
        self._memory = memory
        self._rules = rules

    def routes(self) -> dict[str, Any]:
        return {
            "GET /me": lambda r: self._profile(r.customer_id),
            "GET /me/orders": lambda r: self._orders(r.customer_id),
            "POST /tickets": lambda r: self._open(r),
            "GET /tickets": lambda r: self._tickets(r.customer_id),
            "GET /tickets/{id}": lambda r: customer_ticket(self._owned(r)),
            "GET /tickets/{id}/events": lambda r: self._events(r),
            "POST /tickets/{id}/messages": lambda r: self._reply(self._owned(r), r.text("message")),
            "POST /tickets/{id}/human": lambda r: self._ask_for_human(self._owned(r)),
            "POST /tickets/{id}/csat": lambda r: self._rate(self._owned(r), r),
        }

    def _profile(self, customer_id: str) -> dict[str, Any]:
        customer = self._store.customers.get(customer_id)
        return {"customer_id": customer_id, "name": customer["name"], "tier": customer.get("tier")}

    def _orders(self, customer_id: str) -> list[dict[str, Any]]:
        orders = self._store.orders.list_for_customer(customer_id)
        return [order_summary(o, self._store.sellers.get(o["seller_id"])) for o in orders]

    def _open(self, request: Request) -> dict[str, Any]:
        order_id = str(request.body.get("order_id") or "")
        if order_id and self._store.orders.get(order_id)["customer_id"] != request.customer_id:
            raise ApiError(404, "Order not found.")
        ticket = self._create(request.customer_id, request.text("subject", 200), order_id)
        self._post_to_agent(ticket, request.text("message"))
        return customer_ticket(ticket)

    def _create(self, customer_id: str, subject: str, order_id: str, **extra) -> dict[str, Any]:
        now = to_iso(utc_now())
        ticket = {
            "ticket_id": str(uuid.uuid4()),
            "display_id": f"T-{1000 + self._store.metrics.next_number('ticket')}",
            "customer_id": customer_id,
            "subject": subject,
            "status": S.NEW.value,
            "created_at": now,
            "updated_at": now,
            "reopened_count": 0,
            **({"order_id": order_id} if order_id else {}),
            **extra,
        }
        self._store.tickets.create(ticket)
        self._store.metrics.increment("tickets_created")
        return ticket

    def _tickets(self, customer_id: str) -> list[dict[str, Any]]:
        return [customer_ticket(t) for t in self._store.tickets.list_for_customer(customer_id)]

    def _events(self, request: Request) -> list[dict[str, Any]]:
        ticket = self._owned(request)
        after = int(request.query.get("after", "0"))
        stored = self._store.events.list_after(ticket["ticket_id"], after)
        return [event_view(e) for e in stored if events.visible_to_customer(e)]

    def _reply(self, ticket: dict[str, Any], text: str) -> dict[str, Any]:
        if ticket["status"] == S.CLOSED and self._past_reopen_window(ticket):
            follow_up = self._create(
                ticket["customer_id"],
                f"Follow-up to {ticket['display_id']}",
                ticket.get("order_id", ""),
                linked_ticket_id=ticket["ticket_id"],
            )
            self._post_to_agent(follow_up, text)
            return {"routed_to": "agent", "ticket": customer_ticket(follow_up)}
        if ticket["status"] in HUMAN_OWNED:
            self._store.events.append(ticket["ticket_id"], [events.message("customer", text)])
            self._memory.append(ticket, text, "USER")
            return {"routed_to": "staff", "ticket": customer_ticket(ticket)}
        self._post_to_agent(ticket, text)
        return {"routed_to": "agent", "ticket": customer_ticket(ticket)}

    def _post_to_agent(self, ticket: dict[str, Any], text: str) -> None:
        [stored] = self._store.events.append(
            ticket["ticket_id"], [events.message("customer", text)]
        )
        self._queue.enqueue(
            ticket["ticket_id"], WorkKind.CUSTOMER_MESSAGE, {"event_seq": stored["seq"]}
        )

    def _ask_for_human(self, ticket: dict[str, Any]) -> dict[str, Any]:
        status = ticket["status"]
        if status in (S.ESCALATED, S.HUMAN_HANDLING):
            return customer_ticket(ticket)
        if status == S.AGENT_WORKING:
            updated = self._store.tickets.update(ticket["ticket_id"], {"human_requested": True})
        else:
            updated = self._store.tickets.transition(
                ticket["ticket_id"],
                {s.value for s in CAN_ASK_FOR_HUMAN},
                {"status": S.ESCALATED.value},
            )
            self._store.events.append(
                ticket["ticket_id"], [events.status_change(status, S.ESCALATED, "customer")]
            )
        [notice] = self._store.events.append(ticket["ticket_id"], [events.notice(HUMAN_NOTICE)])
        self._queue.enqueue(
            ticket["ticket_id"], WorkKind.BRIEF_REQUEST, {"event_seq": notice["seq"]}
        )
        self._store.metrics.increment("human_requests")
        return customer_ticket(updated)

    def _rate(self, ticket: dict[str, Any], request: Request) -> dict[str, Any]:
        score = request.text("score")
        if score not in ("up", "down"):
            raise ApiError(400, "score must be up or down.")
        if ticket["status"] not in CAN_RATE:
            raise ApiError(409, "You can rate a ticket once it is resolved.")
        csat = {"score": score, "comment": str(request.body.get("comment", ""))[:500]}
        updated = self._store.tickets.update(ticket["ticket_id"], {"csat": csat})
        self._store.metrics.increment(f"csat_{score}")
        return customer_ticket(updated)

    def _owned(self, request: Request) -> dict[str, Any]:
        try:
            ticket = self._store.tickets.get(request.path["id"])
        except RecordNotFound:
            raise ApiError(404, "Ticket not found.") from None
        if ticket["customer_id"] != request.customer_id:
            raise ApiError(404, "Ticket not found.")
        return ticket

    def _past_reopen_window(self, ticket: dict[str, Any]) -> bool:
        closed_at = from_iso(ticket.get("closed_at") or ticket["updated_at"])
        return utc_now() - closed_at > timedelta(days=self._rules().reopen_window_days)
