"""Closes resolved tickets that stayed quiet for the configured number of hours."""

from collections.abc import Callable
from datetime import datetime, timedelta

from stacklift import events
from stacklift.clock import from_iso, to_iso
from stacklift.store import StaleWrite, Store
from stacklift.tickets import TicketStatus


def close_quiet_tickets(
    store: Store, quiet_hours: int, now: datetime, on_closed: Callable[[str], None]
) -> int:
    cutoff = now - timedelta(hours=quiet_hours)
    closed = 0
    for ticket in store.tickets.list_by_status(TicketStatus.RESOLVED):
        if from_iso(ticket["updated_at"]) > cutoff:
            continue
        try:
            store.tickets.transition(
                ticket["ticket_id"],
                {TicketStatus.RESOLVED.value},
                {"status": TicketStatus.CLOSED.value, "closed_at": to_iso(now)},
            )
        except StaleWrite:
            continue
        store.events.append(
            ticket["ticket_id"], [events.status_change("RESOLVED", "CLOSED", "quiet")]
        )
        on_closed(ticket["ticket_id"])
        closed += 1
    return closed
