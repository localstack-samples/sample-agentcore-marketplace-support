"""AgentCore Runtime entry point: POST /invocations streams one turn as server-sent events."""

import logging
from functools import cache

import boto3
from bedrock_agentcore.runtime import BedrockAgentCoreApp

from support_agent.config import Settings, read_secret
from support_agent.gateway import ClientCredentials, TokenSource, open_gateway
from support_agent.memory import ConversationMemory
from support_agent.model import build_model
from support_agent.request import TurnRequest
from support_agent.turn import TurnDependencies, run_turn

logging.basicConfig(level=logging.INFO)

app = BedrockAgentCoreApp()


@app.entrypoint
async def invoke(payload: dict, context):
    request = TurnRequest.model_validate(payload)
    async for event in run_turn(request, dependencies()):
        yield event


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
    )


if __name__ == "__main__":
    app.run()
