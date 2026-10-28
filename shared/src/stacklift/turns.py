"""The invoker's work: run one agent turn for a ticket and apply the checked outcome."""

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from stacklift import events
from stacklift.agent_runtime import SessionsDisabled, session_id
from stacklift.clock import from_iso, to_iso, utc_now
from stacklift.consistency import ToolObservation, Verdict, reconcile
from stacklift.notify import Notifier, audience_for
from stacklift.sse import EventBuffer
from stacklift.store import RecordNotFound, StaleWrite, Store
from stacklift.tickets import Outcome as TurnOutcome
from stacklift.tickets import (
    TicketStatus,
    WorkKind,
    accepts_work,
    is_reopen,
    moves_to_agent_working,
)

logger = logging.getLogger(__name__)


class AgentSessions(Protocol):
    def stream_turn(self, runtime_session_id: str, payload: dict[str, Any]) -> Iterator[Any]: ...

    def stop_session(self, ticket_id: str) -> None: ...


STOP_SESSION_AFTER = frozenset({"ESCALATED"})
HUMAN_OWNED_FOR_BRIEF = frozenset({"ESCALATED", "HUMAN_HANDLING"})
FAILURE_BRIEF = {
    "summary": "Agent unavailable. The agent could not finish this ticket.",
    "category": "agent_failure",
    "sentiment": "neutral",
}


class TurnFailed(RuntimeError):
    """The agent stream ended without a finished turn. SQS retries the work item."""


@dataclass
class TurnRecord:
    """What the invoker saw while the agent streamed one turn."""

    observations: list[ToolObservation] = field(default_factory=list)
    finish: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    def note(self, trace: dict[str, Any]) -> None:
        kind = trace.get("type")
        if kind == "tool.result":
            self.observations.append(
                ToolObservation(
                    trace.get("tool", ""),
                    trace.get("status", ""),
                    trace.get("code", ""),
                    trace.get("approval_id", ""),
                )
            )
        elif kind == "turn.finished":
            self.finish = trace
        elif kind == "usage":
            self.input_tokens += int(trace.get("input_tokens", 0))
            self.output_tokens += int(trace.get("output_tokens", 0))
        elif kind == "error" or "error" in trace:
            self.errors.append(str(trace.get("message") or trace.get("error")))


class TurnRunner:
    def __init__(self, store: Store, agent: AgentSessions, notifier: Notifier):
        self._store = store
        self._agent = agent
        self._notifier = notifier

    def handle(self, work_item: dict[str, Any], final_attempt: bool) -> None:
        ticket = self._store.tickets.get(work_item["ticket_id"])
        kind = work_item["kind"]
        if kind == WorkKind.BRIEF_REQUEST:
            ticket = self._escalate_for_person(ticket)
        if not accepts_work(ticket["status"], kind):
            self._log(
                ticket,
                events.staff_event("work.skipped", {"kind": kind, "status": ticket["status"]}),
            )
            return
        payload = self._payload(ticket, work_item)
        ticket = self._start(ticket, kind)
        record = self._run(ticket, payload)
        if record.finish:
            self._apply(ticket, kind, record)
        elif final_attempt:
            self._give_up(ticket, record)
        else:
            raise TurnFailed("; ".join(record.errors) or "the turn ended without finish_turn")

    def _escalate_for_person(self, ticket: dict[str, Any]) -> dict[str, Any]:
        """The customer asked for a person during a turn; the queue ran that turn first."""
        if not ticket.get("human_requested") or ticket["status"] in HUMAN_OWNED_FOR_BRIEF:
            return ticket
        updated = self._store.tickets.transition(
            ticket["ticket_id"], {ticket["status"]}, {"status": TicketStatus.ESCALATED.value}
        )
        self._log(ticket, events.status_change(ticket["status"], updated["status"], "customer"))
        return updated

    def _payload(self, ticket: dict[str, Any], work_item: dict[str, Any]) -> dict[str, Any]:
        customer = self._store.customers.get(ticket["customer_id"])
        payload = {
            "kind": work_item["kind"],
            "ticket": {
                "ticket_id": ticket["ticket_id"],
                "display_id": ticket["display_id"],
                "customer_id": ticket["customer_id"],
                "customer_first_name": customer["name"].split()[0],
                "order_id": ticket.get("order_id", ""),
                "status": ticket["status"],
                "reopened": is_reopen(ticket["status"]),
            },
        }
        payload.update(self._turn_input(ticket, work_item))
        return payload

    def _turn_input(self, ticket: dict[str, Any], work_item: dict[str, Any]) -> dict[str, Any]:
        ref = work_item.get("ref", {})
        if work_item["kind"] == WorkKind.CUSTOMER_MESSAGE:
            event = self._store.events.get(ticket["ticket_id"], int(ref["event_seq"]))
            return {"message": {"text": event["payload"]["text"]}}
        if work_item["kind"] == WorkKind.APPROVAL_DECISION:
            approval = self._store.approvals.get(ref["approval_id"])
            return {"approval": _approval_input(approval)}
        return {}

    def _start(self, ticket: dict[str, Any], kind: str) -> dict[str, Any]:
        if not moves_to_agent_working(kind) or ticket["status"] == TicketStatus.AGENT_WORKING:
            return ticket
        changes: dict[str, Any] = {"status": TicketStatus.AGENT_WORKING.value}
        if is_reopen(ticket["status"]):
            changes["reopened_count"] = int(ticket.get("reopened_count", 0)) + 1
        updated = self._store.tickets.transition(ticket["ticket_id"], {ticket["status"]}, changes)
        self._log(ticket, events.status_change(ticket["status"], updated["status"], kind))
        return updated

    def _run(self, ticket: dict[str, Any], payload: dict[str, Any]) -> TurnRecord:
        record = TurnRecord()
        buffer = EventBuffer(lambda batch: self._store.events.append(ticket["ticket_id"], batch))
        try:
            for trace in self._agent.stream_turn(session_id(ticket["ticket_id"]), payload):
                trace = (
                    trace if isinstance(trace, dict) else {"type": "error", "message": str(trace)}
                )
                record.note(trace)
                buffer.add(events.from_agent(trace))
        finally:
            buffer.flush()
        self._count_tokens(record)
        return record

    def _apply(self, ticket: dict[str, Any], kind: str, record: TurnRecord) -> None:
        finish = record.finish
        verdict = self._verdict(ticket, finish, record)
        if verdict.overridden:
            self._log(
                ticket,
                events.staff_event(
                    "guardrail.override",
                    {
                        "proposed": finish["outcome"],
                        "applied": verdict.outcome.value,
                        "reason": verdict.override_reason,
                    },
                ),
            )
            self._store.metrics.increment("guardrail_overrides")
        self._log(ticket, events.message("ai", finish["customer_message"]))
        if kind == WorkKind.BRIEF_REQUEST:
            changes = {**_brief_fields(finish), "human_requested": False}
            updated = self._store.tickets.update(ticket["ticket_id"], changes)
            self._notify(updated, finish["brief"]["summary"])
            self._stop_session(updated)
            return
        self._close_turn(ticket, verdict, finish)

    def _verdict(
        self, ticket: dict[str, Any], finish: dict[str, Any], record: TurnRecord
    ) -> Verdict:
        proposed = TurnOutcome(finish["outcome"])
        latest = self._store.tickets.get(ticket["ticket_id"])
        if latest.get("human_requested") and proposed is not TurnOutcome.ESCALATED:
            return Verdict(TurnOutcome.ESCALATED, override_reason="the customer asked for a human")
        return reconcile(
            proposed,
            finish.get("approval_id") or "",
            record.observations,
            lambda approval_id: self._is_pending(ticket, approval_id),
        )

    def _close_turn(self, ticket: dict[str, Any], verdict: Verdict, finish: dict[str, Any]) -> None:
        changes = {
            "status": verdict.outcome.value,
            "human_requested": False,
            **_brief_fields(finish),
        }
        if verdict.approval_id:
            changes["approval_id"] = verdict.approval_id
        if verdict.outcome is TurnOutcome.RESOLVED:
            changes["resolved_at"] = to_iso(utc_now())
        if not ticket.get("first_response_at"):
            changes["first_response_at"] = self._first_response(ticket)
        updated = self._store.tickets.transition(
            ticket["ticket_id"], {TicketStatus.AGENT_WORKING.value}, changes
        )
        self._log(
            ticket, events.status_change(TicketStatus.AGENT_WORKING, updated["status"], "turn")
        )
        self._store.metrics.increment(f"outcome_{verdict.outcome.value.lower()}")
        self._notify(updated, finish["customer_message"])
        self._stop_session(updated)

    def _give_up(self, ticket: dict[str, Any], record: TurnRecord) -> None:
        logger.error("giving up on ticket %s: %s", ticket["ticket_id"], record.errors)
        changes = {
            "status": TicketStatus.ESCALATED.value,
            "brief": FAILURE_BRIEF,
            "category": FAILURE_BRIEF["category"],
        }
        try:
            updated = self._store.tickets.transition(
                ticket["ticket_id"], {TicketStatus.AGENT_WORKING.value, ticket["status"]}, changes
            )
        except StaleWrite:
            return
        self._log(ticket, events.notice("A support specialist will take over this conversation."))
        self._store.metrics.increment("outcome_escalated")
        self._notify(updated, FAILURE_BRIEF["summary"])

    def _stop_session(self, ticket: dict[str, Any]) -> None:
        """Staff own escalated tickets, so the agent session is not needed until a reopen."""
        if ticket["status"] not in STOP_SESSION_AFTER:
            return
        try:
            self._agent.stop_session(ticket["ticket_id"])
        except SessionsDisabled:
            return
        except Exception:
            logger.info("no running session to stop for %s", ticket["ticket_id"])
            return
        self._log(ticket, events.staff_event("session.stopped", {"reason": ticket["status"]}))

    def _notify(self, ticket: dict[str, Any], summary: str) -> None:
        audience = audience_for(ticket["status"])
        if not audience:
            return
        message_id = self._notifier.publish(audience, ticket, summary)
        self._log(
            ticket,
            events.staff_event(
                "notification.sent", {"audience": audience, "message_id": message_id}
            ),
        )

    def _first_response(self, ticket: dict[str, Any]) -> str:
        now = utc_now()
        waited = (now - from_iso(ticket["created_at"])).total_seconds()
        self._store.metrics.increment("first_response_seconds", round(waited))
        self._store.metrics.increment("first_responses")
        return to_iso(now)

    def _is_pending(self, ticket: dict[str, Any], approval_id: str) -> bool:
        if not approval_id:
            return False
        try:
            approval = self._store.approvals.get(approval_id)
        except RecordNotFound:
            return False
        return approval["status"] == "PENDING" and approval["ticket_id"] == ticket["ticket_id"]

    def _count_tokens(self, record: TurnRecord) -> None:
        self._store.metrics.increment("turns")
        self._store.metrics.increment("input_tokens", record.input_tokens)
        self._store.metrics.increment("output_tokens", record.output_tokens)

    def _log(self, ticket: dict[str, Any], event: dict[str, Any]) -> None:
        self._store.events.append(ticket["ticket_id"], [event])


def _approval_input(approval: dict[str, Any]) -> dict[str, Any]:
    return json.loads(
        json.dumps(
            {
                "approval_id": approval["approval_id"],
                "decision": "REJECTED" if approval["status"] == "REJECTED" else "APPROVED",
                "action": approval["action"],
                "amount": approval["amount"],
                "decided_by": approval.get("decided_by", "Support"),
                "note": approval.get("note", ""),
            },
            default=float,
        )
    )


def _brief_fields(finish: dict[str, Any]) -> dict[str, Any]:
    brief = finish.get("brief") or {}
    if not brief:
        return {}
    return {
        "brief": events.storable(brief),
        "category": brief.get("category", ""),
        "sentiment": brief.get("sentiment", ""),
    }
