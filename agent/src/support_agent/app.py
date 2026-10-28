"""AgentCore Runtime entry point.

The triage agent streams one ticket turn as server-sent events. The same image runs the
returns specialist when AGENT_ROLE is returns_specialist; it answers with one JSON envelope.
"""

import logging
import os
from functools import cache

import boto3
from bedrock_agentcore.runtime import BedrockAgentCoreApp

from support_agent.config import Settings, read_secret
from support_agent.gateway import (
    SPECIALIST_TOOL,
    ClientCredentials,
    SpecialistClient,
    TokenSource,
    open_gateway,
)
from support_agent.memory import ConversationMemory
from support_agent.model import build_model
from support_agent.request import TurnRequest
from support_agent.specialist import SPECIALIST_TOOLS, SpecialistRequest, run_specialist
from support_agent.turn import RemoteTool, TurnDependencies, run_turn

SPECIALIST_ROLE = "returns_specialist"
# The triage agent keeps these even when the specialist owns returns and claims.
SHARED_TOOLS = frozenset({"get_order", "search_policies"})

logging.basicConfig(level=logging.INFO)

app = BedrockAgentCoreApp()


async def triage(payload: dict, context):
    request = TurnRequest.model_validate(payload)
    async for event in run_turn(request, dependencies()):
        yield event


async def returns_specialist(payload: dict, context) -> dict:
    return await run_specialist(SpecialistRequest.model_validate(payload), dependencies())


app.entrypoint(returns_specialist if os.environ.get("AGENT_ROLE") == SPECIALIST_ROLE else triage)


@cache
def dependencies() -> TurnDependencies:
    settings = Settings.from_env()
    credentials = ClientCredentials(
        token_url=settings.token_url,
        client_id=settings.gateway_client_id,
        client_secret=lambda: read_secret(settings.gateway_client_secret_arn),
        scope=settings.tools_scope,
    )
    tokens = TokenSource(credentials)
    return TurnDependencies(
        settings=settings,
        model=build_model(settings),
        memory=ConversationMemory(boto3.client("bedrock-agentcore"), settings.memory_id),
        open_gateway=lambda: open_gateway(settings.gateway_url, tokens),
        remote_tools=_remote_tools(settings, tokens),
    )


def _remote_tools(settings: Settings, tokens: TokenSource) -> tuple[RemoteTool, ...]:
    if not settings.specialist_url:
        return ()
    client = SpecialistClient(settings.specialist_url, tokens)
    owned = SPECIALIST_TOOLS - SHARED_TOOLS
    return (RemoteTool(client, SPECIALIST_TOOL, frozenset(owned)),)


if __name__ == "__main__":
    app.run()
