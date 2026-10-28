"""MCP access to AgentCore Gateway with a Cognito client-credentials token."""

import base64
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TOKEN_REFRESH_MARGIN_SECONDS = 60


@dataclass(frozen=True)
class ClientCredentials:
    token_url: str
    client_id: str
    client_secret: Callable[[], str]
    scope: str


class TokenSource:
    """Caches one access token until shortly before it expires. Each token request is billed."""

    def __init__(self, credentials: ClientCredentials, clock: Callable[[], float] = time.time):
        self._credentials = credentials
        self._clock = clock
        self._token = ""
        self._expires_at = 0.0

    def token(self) -> str:
        if self._clock() >= self._expires_at - TOKEN_REFRESH_MARGIN_SECONDS:
            self._token, lifetime = self._fetch()
            self._expires_at = self._clock() + lifetime
        return self._token

    def _fetch(self) -> tuple[str, float]:
        creds = self._credentials
        basic = base64.b64encode(f"{creds.client_id}:{creds.client_secret()}".encode()).decode()
        response = httpx.post(
            creds.token_url,
            data={"grant_type": "client_credentials", "scope": creds.scope},
            headers={"Authorization": f"Basic {basic}"},
            timeout=10,
        )
        response.raise_for_status()
        body = response.json()
        return body["access_token"], float(body.get("expires_in", 3600))


class GatewaySession:
    def __init__(self, session: ClientSession):
        self._session = session

    async def list_tools(self) -> list:
        tools, cursor = [], None
        while True:
            page = (
                await self._session.list_tools(cursor=cursor)
                if cursor
                else await self._session.list_tools()
            )
            tools.extend(page.tools)
            cursor = page.nextCursor
            if not cursor:
                return tools

    async def call(self, name: str, arguments: dict) -> str:
        result = await self._session.call_tool(name, arguments)
        return "".join(getattr(block, "text", "") for block in result.content)


@asynccontextmanager
async def open_gateway(url: str, tokens: TokenSource) -> AsyncIterator[GatewaySession]:
    headers = {"Authorization": f"Bearer {tokens.token()}"}
    async with (
        httpx2.AsyncClient(headers=headers, timeout=60) as http,
        streamable_http_client(url, http_client=http, terminate_on_close=False) as streams,
        ClientSession(*streams[:2]) as session,
    ):
        await session.initialize()
        yield GatewaySession(session)
