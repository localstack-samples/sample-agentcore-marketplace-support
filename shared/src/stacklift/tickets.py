"""Ticket statuses and which work each status accepts."""

from enum import StrEnum


class TicketStatus(StrEnum):
    NEW = "NEW"
    AGENT_WORKING = "AGENT_WORKING"
    AWAITING_CUSTOMER = "AWAITING_CUSTOMER"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    ESCALATED = "ESCALATED"
    HUMAN_HANDLING = "HUMAN_HANDLING"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class WorkKind(StrEnum):
    CUSTOMER_MESSAGE = "customer_message"
    APPROVAL_DECISION = "approval_decision"
    BRIEF_REQUEST = "brief_request"


class Outcome(StrEnum):
    RESOLVED = "RESOLVED"
    AWAITING_CUSTOMER = "AWAITING_CUSTOMER"
    ESCALATED = "ESCALATED"
    PENDING_APPROVAL = "PENDING_APPROVAL"


S = TicketStatus

# AGENT_WORKING appears in each set so that an SQS retry of a failed turn can run again.
WORK_ACCEPTED_FROM: dict[WorkKind, frozenset[TicketStatus]] = {
    WorkKind.CUSTOMER_MESSAGE: frozenset(
        {S.NEW, S.AWAITING_CUSTOMER, S.AGENT_WORKING, S.RESOLVED, S.CLOSED}
    ),
    WorkKind.APPROVAL_DECISION: frozenset({S.PENDING_APPROVAL, S.AGENT_WORKING}),
    WorkKind.BRIEF_REQUEST: frozenset({S.ESCALATED, S.HUMAN_HANDLING}),
}

HUMAN_OWNED = frozenset({S.ESCALATED, S.HUMAN_HANDLING, S.PENDING_APPROVAL})
QUEUE_VIEWS = {
    "PENDING_APPROVAL": (S.PENDING_APPROVAL,),
    "ESCALATED": (S.ESCALATED,),
    "HUMAN_HANDLING": (S.HUMAN_HANDLING,),
    "OPEN": (
        S.NEW,
        S.AGENT_WORKING,
        S.AWAITING_CUSTOMER,
        S.PENDING_APPROVAL,
        S.ESCALATED,
        S.HUMAN_HANDLING,
    ),
}


def accepts_work(status: str, kind: str) -> bool:
    return TicketStatus(status) in WORK_ACCEPTED_FROM[WorkKind(kind)]


def is_reopen(status: str) -> bool:
    return status in (S.RESOLVED, S.CLOSED)


def moves_to_agent_working(kind: str) -> bool:
    """A brief request leaves the ticket with staff; every other kind hands it to the agent."""
    return WorkKind(kind) is not WorkKind.BRIEF_REQUEST
