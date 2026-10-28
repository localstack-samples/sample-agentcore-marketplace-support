"""The returns specialist: a second agent that owns return, refund and guarantee tools.

The triage agent reaches it through a gateway HTTP target. The specialist answers
with the same result envelope as a tool, so the invoker's checks still see every
approval request and every required escalation.
"""

from typing import Any

from pydantic import BaseModel
from strands import Agent

from support_agent.binding import BoundToolset, model_name
from support_agent.prompts import SPECIALIST_PROMPT
from support_agent.trace import TraceRecorder

SPECIALIST_TOOLS = frozenset(
    {
        "get_order",
        "check_return_eligibility",
        "create_return",
        "issue_refund",
        "check_guarantee_eligibility",
        "file_guarantee_claim",
        "search_policies",
    }
)
# The most binding result wins when the specialist calls several tools.
STATUS_PRIORITY = (
    "ESCALATE_REQUIRED",
    "REQUIRES_APPROVAL",
    "REFUNDED",
    "APPROVED",
    "NOT_ALLOWED",
    "NOT_FOUND",
    "ERROR",
    "OK",
)


class SpecialistRequest(BaseModel):
    ticket_id: str
    request: str


async def run_specialist(request: SpecialistRequest, deps) -> dict[str, Any]:
    recorder = TraceRecorder()
    async with deps.open_gateway() as gateway:
        listed = [t for t in await gateway.list_tools() if model_name(t.name) in SPECIALIST_TOOLS]
        toolset = BoundToolset(gateway, request.ticket_id, recorder, deps.settings.max_tool_calls)
        agent = Agent(
            model=deps.model,
            tools=toolset.all_tools(listed),
            system_prompt=SPECIALIST_PROMPT,
            callback_handler=None,
        )
        answer = await agent.invoke_async(request.request)
    results = [e for e in recorder.drain() if e["type"] == "tool.result"]
    return specialist_envelope(str(answer).strip(), results)


def specialist_envelope(answer: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    deciding = min(results, key=_rank, default={"status": "OK", "code": ""})
    approval_ids = [r["approval_id"] for r in results if r.get("approval_id")]
    return {
        "status": deciding["status"],
        "code": deciding.get("code", ""),
        "data": {
            "approval_id": approval_ids[-1] if approval_ids else "",
            "actions": [f"{r['tool']}: {r['status']} {r.get('code', '')}".strip() for r in results],
        },
        "message_for_agent": answer,
    }


def _rank(result: dict[str, Any]) -> int:
    status = result.get("status", "ERROR")
    return STATUS_PRIORITY.index(status) if status in STATUS_PRIORITY else len(STATUS_PRIORITY)
