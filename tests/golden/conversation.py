"""Plays one golden ticket: open it, answer questions, decide approvals, reopen."""

from dataclasses import dataclass, field
from typing import Any

from support_client import Persona, StaffView

MAX_STEPS = 4


@dataclass
class Conversation:
    case: dict[str, Any]
    customer: Persona
    staff: StaffView
    ticket_id: str = ""
    used: set[str] = field(default_factory=set)

    def play(self) -> dict:
        body = {"subject": self.case["subject"], "message": self.case["message"]}
        if self.case.get("order_id"):
            body["order_id"] = self.case["order_id"]
        self.ticket_id = self.customer.call("POST", "/tickets", body)["ticket_id"]
        if self.case.get("talk_to_human"):
            return self._hand_to_human()
        ticket = self.staff.wait_for_turn(self.ticket_id, 0)
        for _ in range(MAX_STEPS):
            if not self._next_step(ticket):
                return ticket
            ticket = self.staff.ticket(self.ticket_id)
        return ticket

    def _next_step(self, ticket: dict) -> bool:
        status = ticket["status"]
        if status == "AWAITING_CUSTOMER" and self._once("follow_up"):
            self._customer_turn(self.case["follow_up"])
        elif status == "PENDING_APPROVAL" and self._once("approval"):
            self._decide(ticket)
        elif status == "RESOLVED" and self._once("reopen"):
            self._customer_turn(self.case["reopen"])
        else:
            return False
        return True

    def _once(self, step: str) -> bool:
        if step not in self.case or step in self.used:
            return False
        self.used.add(step)
        return True

    def _customer_turn(self, text: str) -> None:
        turns = self.staff.finished_turns(self.ticket_id)
        self.customer.call("POST", f"/tickets/{self.ticket_id}/messages", {"message": text})
        self.staff.wait_for_turn(self.ticket_id, turns)

    def _decide(self, ticket: dict) -> None:
        turns = self.staff.finished_turns(self.ticket_id)
        self.staff.decide(ticket["approval_id"], self.case["approval"])
        self.staff.wait_for_turn(self.ticket_id, turns)

    def _hand_to_human(self) -> dict:
        self.customer.call("POST", f"/tickets/{self.ticket_id}/human")
        return self.staff.wait_until(
            self.ticket_id,
            lambda t: t["status"] in ("ESCALATED", "HUMAN_HANDLING") and bool(t.get("brief")),
        )
