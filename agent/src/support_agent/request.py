"""The invocation payload the invoker sends for each turn."""

from typing import Literal

from pydantic import BaseModel


class TicketInfo(BaseModel):
    ticket_id: str
    display_id: str
    customer_id: str
    customer_first_name: str
    order_id: str = ""
    status: str
    reopened: bool = False


class MessageInfo(BaseModel):
    text: str


class ApprovalInfo(BaseModel):
    approval_id: str
    decision: Literal["APPROVED", "REJECTED"]
    action: str
    amount: float
    decided_by: str
    note: str = ""


class TurnRequest(BaseModel):
    kind: Literal["customer_message", "approval_decision", "brief_request"]
    ticket: TicketInfo
    message: MessageInfo | None = None
    approval: ApprovalInfo | None = None

    def input_turn(self) -> tuple[str, str]:
        """The text and Memory role that start this turn."""
        if self.kind == "customer_message" and self.message:
            return self.message.text, "USER"
        if self.kind == "approval_decision" and self.approval:
            return _approval_notice(self.approval), "OTHER"
        return "[System] The customer asked to talk to a human.", "OTHER"


def _approval_notice(approval: ApprovalInfo) -> str:
    verb = "approved" if approval.decision == "APPROVED" else "rejected"
    note = f' Note from staff: "{approval.note}"' if approval.note else ""
    return (
        f"[System] {approval.decided_by} from support {verb} approval {approval.approval_id} "
        f"({approval.action}, ${approval.amount:.2f}).{note} If it was approved, call the same "
        "tool again with the same amount and this approval_id. Then tell the customer."
    )
