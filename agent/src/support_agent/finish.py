"""finish_turn: the local tool that ends every turn with a structured outcome."""

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from strands.tools.tools import PythonAgentTool

from support_agent.binding import tool_result

OUTCOMES = ("RESOLVED", "AWAITING_CUSTOMER", "ESCALATED", "PENDING_APPROVAL")


class Brief(BaseModel):
    summary: str = Field(min_length=1)
    category: str = Field(min_length=1)
    sentiment: Literal["positive", "neutral", "negative"]
    actions_tried: list[str] = []
    guardrails_hit: list[str] = []
    suggested_reply: str = ""


class FinishTurn(BaseModel):
    outcome: Literal["RESOLVED", "AWAITING_CUSTOMER", "ESCALATED", "PENDING_APPROVAL"]
    customer_message: str = Field(min_length=1)
    approval_id: str = ""
    brief: Brief | None = None

    @field_validator("approval_id", mode="before")
    @classmethod
    def _blank_when_missing(cls, value: Any) -> str:
        return value or ""

    @model_validator(mode="after")
    def _handoff_details(self) -> "FinishTurn":
        if self.outcome in ("ESCALATED", "PENDING_APPROVAL") and self.brief is None:
            raise ValueError(f"brief is required when the outcome is {self.outcome}")
        if self.outcome == "PENDING_APPROVAL" and not self.approval_id:
            raise ValueError("approval_id is required when the outcome is PENDING_APPROVAL")
        return self


class TurnFinisher:
    def __init__(self, brief_request: bool):
        self._brief_request = brief_request
        self._payload: FinishTurn | None = None

    @property
    def finished(self) -> bool:
        return self._payload is not None

    @property
    def payload(self) -> FinishTurn:
        if self._payload is None:
            raise RuntimeError("finish_turn was not called")
        return self._payload

    def tool(self) -> PythonAgentTool:
        return PythonAgentTool("finish_turn", FINISH_TURN_SPEC, self._finish)

    def _finish(self, tool_use: dict, **state: Any) -> dict:
        try:
            payload = FinishTurn.model_validate(tool_use["input"])
        except ValidationError as error:
            return tool_result(tool_use, "error", f"Invalid finish_turn: {error}. Call it again.")
        if self._brief_request and payload.outcome != "ESCALATED":
            return tool_result(tool_use, "error", "This turn must finish with outcome ESCALATED.")
        self._payload = payload
        state["agent"].cancel(after_current_tools=True)
        return tool_result(tool_use, "success", "Turn finished.")


FINISH_TURN_SPEC = {
    "name": "finish_turn",
    "description": (
        "End your turn. Call it exactly once, as your last action, with the outcome and the "
        "message the customer will read."
    ),
    "inputSchema": {
        "json": {
            "type": "object",
            "properties": {
                "outcome": {"type": "string", "enum": list(OUTCOMES)},
                "customer_message": {
                    "type": "string",
                    "description": "Short, friendly reply to the customer.",
                },
                "approval_id": {
                    "type": "string",
                    "description": "Required for PENDING_APPROVAL: the id the tool returned.",
                },
                "brief": {
                    "type": "object",
                    "description": "Required for ESCALATED and PENDING_APPROVAL. Notes for staff.",
                    "properties": {
                        "summary": {"type": "string"},
                        "category": {"type": "string"},
                        "sentiment": {
                            "type": "string",
                            "enum": ["positive", "neutral", "negative"],
                        },
                        "actions_tried": {"type": "array", "items": {"type": "string"}},
                        "guardrails_hit": {"type": "array", "items": {"type": "string"}},
                        "suggested_reply": {"type": "string"},
                    },
                    "required": ["summary", "category", "sentiment"],
                },
            },
            "required": ["outcome", "customer_message"],
        }
    },
}
