"""Reads tickets through the support console API and waits for agent turns."""

import time
from collections.abc import Callable

from api_client import Persona

BUSY = ("NEW", "AGENT_WORKING")
TURN_TIMEOUT_SECONDS = 180
POLL_SECONDS = 3


class StaffView:
    """Reads tickets the way the support console does: full ticket and every event."""

    def __init__(self, staff: Persona):
        self._staff = staff

    def ticket(self, ticket_id: str) -> dict:
        return self._staff.call("GET", f"/console/tickets/{ticket_id}")["ticket"]

    def events(self, ticket_id: str) -> list[dict]:
        return self._staff.call("GET", f"/console/tickets/{ticket_id}/events?after=0")

    def decide(self, approval_id: str, decision: str) -> None:
        note = "Checked by the golden suite."
        self._staff.call(
            "POST", f"/console/approvals/{approval_id}", {"decision": decision, "note": note}
        )

    def finished_turns(self, ticket_id: str) -> int:
        return sum(1 for e in self.events(ticket_id) if e["type"] == "turn.finished")

    def wait_for_turn(self, ticket_id: str, turns_before: int) -> dict:
        def done(ticket: dict) -> bool:
            gave_up = ticket.get("category") == "agent_failure"
            finished = self.finished_turns(ticket_id) > turns_before
            return ticket["status"] not in BUSY and (finished or gave_up)

        return self.wait_until(ticket_id, done)

    def wait_until(self, ticket_id: str, done: Callable[[dict], bool]) -> dict:
        deadline = time.monotonic() + TURN_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            ticket = self.ticket(ticket_id)
            if done(ticket):
                return ticket
            time.sleep(POLL_SECONDS)
        raise TimeoutError(f"ticket {ticket_id} did not settle in {TURN_TIMEOUT_SECONDS} s")
