"""Support console API for staff: queue, ticket details, replies, approvals and KPIs."""

from typing import Any

from stacklift import events
from stacklift.api.http import ApiError, Request, Route
from stacklift.api.views import event_view, queue_item, staff_ticket
from stacklift.clock import to_iso, utc_now
from stacklift.memory_log import MemoryLog
from stacklift.notify import Notifier
from stacklift.queue import WorkQueue
from stacklift.store import RecordNotFound, Store
from stacklift.tickets import QUEUE_VIEWS, TicketStatus, WorkKind

S = TicketStatus
REPLY_FROM = {S.ESCALATED.value, S.HUMAN_HANDLING.value}


class ConsoleDesk:
    def __init__(self, store: Store, queue: WorkQueue, memory: MemoryLog, notifier: Notifier):
        self._store = store
        self._queue = queue
        self._memory = memory
        self._notifier = notifier

    def routes(self) -> dict[str, Route]:
        routes: dict[str, Route] = {
            "GET /console/queue": lambda r: self._queue_view(
                r.query.get("status", "OPEN"), r.staff_name
            ),
            "GET /console/tickets/{id}": lambda r: self._ticket(r.path["id"]),
            "GET /console/tickets/{id}/events": lambda r: self._events(r),
            "POST /console/tickets/{id}/claim": lambda r: self._claim(r.path["id"], r.staff_name),
            "POST /console/tickets/{id}/reply": lambda r: self._reply(r),
            "POST /console/approvals/{id}": lambda r: self._decide(r),
            "GET /console/metrics": lambda r: self._metrics(int(r.query.get("days", "7"))),
        }
        return {key: _staff_only(route) for key, route in routes.items()}

    def _queue_view(self, view: str, staff_name: str) -> list[dict[str, Any]]:
        if view == "MINE":
            mine = self._store.tickets.list_by_status(S.HUMAN_HANDLING)
            return [queue_item(t) for t in mine if t.get("assignee") == staff_name]
        if view not in QUEUE_VIEWS:
            raise ApiError(400, f"Unknown queue view {view}.")
        tickets = [
            t for status in QUEUE_VIEWS[view] for t in self._store.tickets.list_by_status(status)
        ]
        return [queue_item(t) for t in sorted(tickets, key=lambda t: t["updated_at"], reverse=True)]

    def _ticket(self, ticket_id: str) -> dict[str, Any]:
        ticket = self._store.tickets.get(ticket_id)
        customer = self._store.customers.get(ticket["customer_id"])
        details = {
            "ticket": staff_ticket(ticket),
            "customer": {
                "customer_id": customer["customer_id"],
                "name": customer["name"],
                "tier": customer.get("tier", "standard"),
            },
        }
        if ticket.get("approval_id"):
            details["approval"] = staff_ticket(self._store.approvals.get(ticket["approval_id"]))
        return details

    def _events(self, request: Request) -> list[dict[str, Any]]:
        stored = self._store.events.list_after(
            request.path["id"], int(request.query.get("after", "0"))
        )
        return [event_view(e) for e in stored]

    def _claim(self, ticket_id: str, staff_name: str) -> dict[str, Any]:
        updated = self._store.tickets.transition(
            ticket_id,
            {S.ESCALATED.value},
            {"status": S.HUMAN_HANDLING.value, "assignee": staff_name},
        )
        self._store.events.append(
            ticket_id,
            [
                events.status_change(S.ESCALATED, S.HUMAN_HANDLING, f"claimed by {staff_name}"),
                events.notice(f"{staff_name} from StackLift support joined the conversation."),
            ],
        )
        return staff_ticket(updated)

    def _reply(self, request: Request) -> dict[str, Any]:
        staff_name, text = request.staff_name, request.text("message")
        ticket = self._store.tickets.get(request.path["id"])
        if ticket["status"] not in REPLY_FROM:
            raise ApiError(409, "Claim the ticket before you reply.")
        self._store.events.append(
            ticket["ticket_id"], [events.message(f"human:{staff_name}", text)]
        )
        self._memory.append(ticket, f"[Human support · {staff_name}] {text}", "ASSISTANT")
        if not request.body.get("resolve"):
            return staff_ticket(ticket)
        return self._resolve(ticket, staff_name)

    def _resolve(self, ticket: dict[str, Any], staff_name: str) -> dict[str, Any]:
        updated = self._store.tickets.transition(
            ticket["ticket_id"],
            REPLY_FROM,
            {"status": S.RESOLVED.value, "resolved_at": to_iso(utc_now()), "assignee": staff_name},
        )
        message_id = self._notifier.publish("customer", updated, "Resolved by support staff")
        self._store.events.append(
            ticket["ticket_id"],
            [
                events.status_change(ticket["status"], S.RESOLVED, f"resolved by {staff_name}"),
                events.staff_event(
                    "notification.sent", {"audience": "customer", "message_id": message_id}
                ),
            ],
        )
        self._store.metrics.increment("outcome_resolved_by_staff")
        return staff_ticket(updated)

    def _decide(self, request: Request) -> dict[str, Any]:
        staff_name = request.staff_name
        decision = request.text("decision")
        if decision not in ("APPROVE", "REJECT"):
            raise ApiError(400, "decision must be APPROVE or REJECT.")
        try:
            approval = self._store.approvals.get(request.path["id"])
        except RecordNotFound:
            raise ApiError(404, "Approval not found.") from None
        note = str(request.body.get("note", ""))[:500]
        self._store.approvals.decide(
            approval["approval_id"], decision == "APPROVE", staff_name, note
        )
        self._store.events.append(
            approval["ticket_id"],
            [
                events.staff_event(
                    "approval.decided",
                    {"approval_id": approval["approval_id"], "decision": decision, "note": note},
                    actor=f"human:{staff_name}",
                )
            ],
        )
        self._queue.enqueue(
            approval["ticket_id"],
            WorkKind.APPROVAL_DECISION,
            {"approval_id": approval["approval_id"]},
        )
        return staff_ticket(self._store.approvals.get(approval["approval_id"]))

    def _metrics(self, days: int) -> dict[str, Any]:
        per_day = self._store.metrics.last_days(min(max(days, 1), 30))
        live = {
            "pending_approvals": len(self._store.approvals.list_by_status("PENDING")),
            "escalated": len(self._store.tickets.list_by_status(S.ESCALATED)),
            "human_handling": len(self._store.tickets.list_by_status(S.HUMAN_HANDLING)),
        }
        return staff_ticket({"days": per_day, "live": live})


def _staff_only(route: Route) -> Route:
    def guarded(request: Request) -> Any:
        request.require_group("staff")
        return route(request)

    return guarded
