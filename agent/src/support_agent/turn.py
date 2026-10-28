"""One agent turn: load memory, run the model with bound tools, stream the trace."""

import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from mcp import types
from strands import Agent
from strands.models import Model

from support_agent.binding import BoundToolset, ToolGateway, model_name
from support_agent.config import Settings
from support_agent.finish import TurnFinisher
from support_agent.gateway import GatewaySession
from support_agent.memory import ConversationMemory, as_messages
from support_agent.prompts import system_prompt
from support_agent.request import TurnRequest
from support_agent.trace import TraceRecorder, trace_event

logger = logging.getLogger(__name__)

# Sent once when the model answers in plain text instead of ending its turn.
FINISH_REMINDER = (
    "[System] You stopped without calling finish_turn. Call finish_turn now with the outcome "
    "and the message for the customer."
)


@dataclass(frozen=True)
class RemoteTool:
    """A tool served outside the MCP gateway that takes over some gateway tools."""

    client: ToolGateway
    tool: types.Tool
    replaces: frozenset[str]


@dataclass(frozen=True)
class TurnDependencies:
    settings: Settings
    model: Model
    memory: ConversationMemory
    open_gateway: Callable[[], AbstractAsyncContextManager[GatewaySession]]
    remote_tools: tuple[RemoteTool, ...] = ()


async def run_turn(request: TurnRequest, deps: TurnDependencies) -> AsyncIterator[dict[str, Any]]:
    try:
        async for event in Turn(request, deps).events():
            yield event
    except Exception as error:
        logger.exception("turn failed for ticket %s", request.ticket.ticket_id)
        cause = _root_cause(error)
        yield trace_event("error", stage="agent", message=f"{type(cause).__name__}: {cause}"[:500])


class Turn:
    def __init__(self, request: TurnRequest, deps: TurnDependencies):
        self._request = request
        self._deps = deps
        self._actor = request.ticket.customer_id
        self._session = request.ticket.ticket_id
        self._recorder = TraceRecorder()
        self._finisher = TurnFinisher(brief_request=request.kind == "brief_request")
        self._started = time.monotonic()

    async def events(self) -> AsyncIterator[dict[str, Any]]:
        turns = self._deps.memory.history(
            self._actor, self._session, self._deps.settings.memory_load_last_k
        )
        facts = self._customer_facts()
        yield trace_event(
            "turn.started",
            kind=self._request.kind,
            model_id=self._deps.settings.model_id,
            memory_events_loaded=len(turns),
            customer_facts_loaded=len(facts),
        )
        yield trace_event("memory.read", count=len(turns))
        text, role = self._request.input_turn()
        self._deps.memory.append(self._actor, self._session, text, role)
        yield trace_event("memory.write", role=role, count=1)
        async with self._deps.open_gateway() as gateway:
            agent = await self._agent(gateway, facts)
            agent.messages.extend(as_messages(turns + [{"role": role, "text": text}]))
            async for event in self._stream(agent):
                yield event
            if not self._finisher.finished:
                yield trace_event("finish.reminder")
                async for event in self._stream(agent, FINISH_REMINDER):
                    yield event
        async for event in self._finish():
            yield event

    async def _agent(self, gateway: GatewaySession, facts: list[str]) -> Agent:
        listed = await gateway.list_tools()
        brief = self._request.kind == "brief_request"
        remote = () if brief else self._deps.remote_tools
        tools = self._gateway_tools(gateway, listed, brief, remote) + self._remote_tools(remote)
        return Agent(
            model=self._deps.model,
            tools=[*tools, self._finisher.tool()],
            system_prompt=system_prompt(self._request, facts, specialist=bool(remote)),
            callback_handler=None,
        )

    def _gateway_tools(self, gateway, listed, brief: bool, remote: tuple[RemoteTool, ...]) -> list:
        toolset = self._toolset(gateway)
        if brief:
            return toolset.read_only_tools(listed)
        replaced = {name for tool in remote for name in tool.replaces}
        return toolset.all_tools([t for t in listed if model_name(t.name) not in replaced])

    def _remote_tools(self, remote: tuple[RemoteTool, ...]) -> list:
        return [
            bound for tool in remote for bound in self._toolset(tool.client).all_tools([tool.tool])
        ]

    def _toolset(self, client: ToolGateway) -> BoundToolset:
        return BoundToolset(
            client, self._session, self._recorder, self._deps.settings.max_tool_calls
        )

    async def _stream(
        self, agent: Agent, prompt: str | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        text: list[str] = []
        async for item in agent.stream_async(prompt):
            if "data" in item:
                text.append(item["data"])
            elif "message" in item and text:
                yield trace_event("model.text", text="".join(text))
                text = []
            elif "result" in item:
                yield _usage(item["result"], self._deps.settings.model_id)
            for event in self._recorder.drain():
                yield event

    async def _finish(self) -> AsyncIterator[dict[str, Any]]:
        if not self._finisher.finished:
            message = "The turn ended without finish_turn."
            yield trace_event("error", stage="finish_turn", message=message)
            return
        payload = self._finisher.payload
        self._deps.memory.append(self._actor, self._session, payload.customer_message, "ASSISTANT")
        yield trace_event("memory.write", role="ASSISTANT", count=1)
        seconds = round(time.monotonic() - self._started, 1)
        yield trace_event("turn.finished", turn_seconds=seconds, **payload.model_dump())

    def _customer_facts(self) -> list[str]:
        if not self._deps.settings.long_term_memory:
            return []
        message = self._request.message
        query = message.text if message else "customer preferences and history"
        try:
            return self._deps.memory.facts_about(self._actor, query)
        except Exception:
            logger.exception("long-term memory lookup failed")
            return []


def _usage(result, model_id: str) -> dict[str, Any]:
    usage = result.metrics.accumulated_usage
    return trace_event(
        "usage",
        input_tokens=usage.get("inputTokens", 0),
        output_tokens=usage.get("outputTokens", 0),
        model_id=model_id,
    )


def _root_cause(error: BaseException) -> BaseException:
    """Task groups wrap the real failure in exception groups; report the first leaf."""
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error
