"""One agent turn: load memory, run the model with bound tools, stream the trace."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from strands import Agent
from strands.models import Model

from support_agent.binding import BoundToolset
from support_agent.config import Settings
from support_agent.finish import TurnFinisher
from support_agent.gateway import GatewaySession
from support_agent.memory import ConversationMemory, as_messages
from support_agent.prompts import system_prompt
from support_agent.request import TurnRequest
from support_agent.trace import TraceRecorder, trace_event

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TurnDependencies:
    settings: Settings
    model: Model
    memory: ConversationMemory
    open_gateway: Callable[[], AbstractAsyncContextManager[GatewaySession]]


async def run_turn(request: TurnRequest, deps: TurnDependencies) -> AsyncIterator[dict[str, Any]]:
    try:
        async for event in _turn_events(request, deps):
            yield event
    except Exception as error:
        logger.exception("turn failed for ticket %s", request.ticket.ticket_id)
        cause = _root_cause(error)
        yield trace_event("error", stage="agent", message=f"{type(cause).__name__}: {cause}"[:500])


async def _turn_events(request: TurnRequest, deps: TurnDependencies) -> AsyncIterator[dict]:
    actor, session = request.ticket.customer_id, request.ticket.ticket_id
    turns = deps.memory.history(actor, session, deps.settings.memory_load_last_k)
    yield trace_event(
        "turn.started",
        kind=request.kind,
        model_id=deps.settings.model_id,
        memory_events_loaded=len(turns),
    )
    yield trace_event("memory.read", count=len(turns))
    text, role = request.input_turn()
    deps.memory.append(actor, session, text, role)
    yield trace_event("memory.write", role=role, count=1)
    finisher = TurnFinisher(brief_request=request.kind == "brief_request")
    agent = None
    async with deps.open_gateway() as gateway:
        recorder = TraceRecorder()
        agent = await _build_agent(request, deps, gateway, recorder, finisher)
        agent.messages.extend(as_messages(turns + [{"role": role, "text": text}]))
        async for event in _stream(agent, recorder):
            yield event
    async for event in _finish(request, deps, finisher):
        yield event


async def _build_agent(request, deps, gateway, recorder, finisher) -> Agent:
    listed = await gateway.list_tools()
    toolset = BoundToolset(
        gateway, request.ticket.ticket_id, recorder, deps.settings.max_tool_calls
    )
    bound = (
        toolset.read_only_tools(listed)
        if request.kind == "brief_request"
        else toolset.all_tools(listed)
    )
    facts = _customer_facts(request, deps)
    return Agent(
        model=deps.model,
        tools=[*bound, finisher.tool()],
        system_prompt=system_prompt(request, facts),
        callback_handler=None,
    )


async def _stream(agent: Agent, recorder: TraceRecorder) -> AsyncIterator[dict]:
    text: list[str] = []
    async for item in agent.stream_async():
        if "data" in item:
            text.append(item["data"])
        elif "message" in item and text:
            yield trace_event("model.text", text="".join(text))
            text = []
        elif "result" in item:
            usage = item["result"].metrics.accumulated_usage
            yield trace_event(
                "usage",
                input_tokens=usage.get("inputTokens", 0),
                output_tokens=usage.get("outputTokens", 0),
                model_id=agent.model.config.get("model_id", ""),
            )
        for event in recorder.drain():
            yield event


async def _finish(request: TurnRequest, deps: TurnDependencies, finisher: TurnFinisher):
    if not finisher.finished:
        yield trace_event(
            "error", stage="finish_turn", message="The turn ended without finish_turn."
        )
        return
    payload = finisher.payload
    deps.memory.append(
        request.ticket.customer_id, request.ticket.ticket_id, payload.customer_message, "ASSISTANT"
    )
    yield trace_event("memory.write", role="ASSISTANT", count=1)
    yield trace_event("turn.finished", **payload.model_dump())


def _customer_facts(request: TurnRequest, deps: TurnDependencies) -> list[str]:
    if not deps.settings.long_term_memory:
        return []
    query = request.message.text if request.message else "customer preferences and history"
    try:
        return deps.memory.facts_about(request.ticket.customer_id, query)
    except Exception:
        logger.exception("long-term memory lookup failed")
        return []


def _root_cause(error: BaseException) -> BaseException:
    """Task groups wrap the real failure in exception groups; report the first leaf."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error
