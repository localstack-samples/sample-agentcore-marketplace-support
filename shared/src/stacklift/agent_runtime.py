"""Calls to the agent on AgentCore Runtime. One runtime session per ticket."""

import json
from collections.abc import Iterator
from typing import Any

from stacklift.sse import iter_sse_events


def session_id(ticket_id: str) -> str:
    return f"ticket-{ticket_id}"


class SessionsDisabled(RuntimeError):
    """Stopping sessions is switched off for this stack."""


class AgentRuntime:
    def __init__(self, client, runtime_arn: str, stop_sessions: bool = False):
        self._client = client
        self._runtime_arn = runtime_arn
        self._stop_sessions = stop_sessions

    def stream_turn(self, runtime_session_id: str, payload: dict[str, Any]) -> Iterator[Any]:
        response = self._client.invoke_agent_runtime(
            agentRuntimeArn=self._runtime_arn,
            runtimeSessionId=runtime_session_id,
            payload=json.dumps(payload).encode(),
            contentType="application/json",
            accept="text/event-stream",
        )
        yield from iter_sse_events(response["response"].iter_lines())

    def stop_session(self, ticket_id: str) -> None:
        if not self._stop_sessions:
            raise SessionsDisabled("FEATURE_STOP_SESSION is off")
        self._client.stop_runtime_session(
            agentRuntimeArn=self._runtime_arn, runtimeSessionId=session_id(ticket_id)
        )
