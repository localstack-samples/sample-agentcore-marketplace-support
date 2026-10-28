"""The result envelope that every Gateway tool returns to the agent."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    OK = "OK"
    REFUNDED = "REFUNDED"
    APPROVED = "APPROVED"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"
    ESCALATE_REQUIRED = "ESCALATE_REQUIRED"
    NOT_ALLOWED = "NOT_ALLOWED"
    NOT_FOUND = "NOT_FOUND"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ToolResult:
    status: Status
    message_for_agent: str
    code: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        body = {"status": self.status.value, "data": self.data}
        if self.code:
            body["code"] = self.code
        body["message_for_agent"] = self.message_for_agent
        return body


class ToolRefusal(Exception):
    """Raised inside a tool to stop early with a non-OK result."""

    def __init__(self, result: ToolResult):
        super().__init__(result.message_for_agent)
        self.result = result


def ok(data: dict[str, Any], message: str, status: Status = Status.OK) -> ToolResult:
    return ToolResult(status, message, data=data)


def not_found(what: str) -> ToolRefusal:
    return ToolRefusal(ToolResult(Status.NOT_FOUND, f"No {what} found for this customer."))


def not_allowed(code: str, message: str, data: dict[str, Any] | None = None) -> ToolRefusal:
    return ToolRefusal(ToolResult(Status.NOT_ALLOWED, message, code, data or {}))


def escalate(code: str, message: str) -> ToolRefusal:
    return ToolRefusal(ToolResult(Status.ESCALATE_REQUIRED, message, code))


def requires_approval(code: str, approval_id: str, message: str) -> ToolResult:
    return ToolResult(Status.REQUIRES_APPROVAL, message, code, {"approval_id": approval_id})
