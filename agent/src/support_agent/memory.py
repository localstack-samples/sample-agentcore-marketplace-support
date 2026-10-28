"""Conversation history in AgentCore Memory: one session per ticket, one actor per customer.

Only CreateEvent, ListEvents and RetrieveMemoryRecords are used. The agent
rebuilds its message history from Memory on every turn, so a fresh container
behaves exactly like a warm one.
"""

from datetime import UTC, datetime
from typing import Any

ROLE_FOR_MODEL = {"USER": "user", "ASSISTANT": "assistant", "OTHER": "user"}
LONG_TERM_NAMESPACES = ("preferences", "facts")


class ConversationMemory:
    def __init__(self, client, memory_id: str):
        self._client = client
        self._memory_id = memory_id

    def history(self, actor_id: str, session_id: str, limit: int) -> list[dict[str, Any]]:
        """Return the last `limit` conversational turns, oldest first."""
        turns = [turn for event in self._events(actor_id, session_id) for turn in _turns(event)]
        return turns[-limit:]

    def append(self, actor_id: str, session_id: str, text: str, role: str) -> None:
        self._client.create_event(
            memoryId=self._memory_id,
            actorId=actor_id,
            sessionId=session_id,
            eventTimestamp=datetime.now(UTC),
            payload=[{"conversational": {"content": {"text": text}, "role": role}}],
        )

    def facts_about(self, actor_id: str, query: str) -> list[str]:
        """Long-term records that the memory strategies extracted for this customer."""
        facts: list[str] = []
        for kind in LONG_TERM_NAMESPACES:
            records = self._client.retrieve_memory_records(
                memoryId=self._memory_id,
                namespace=f"/customers/{actor_id}/{kind}",
                searchCriteria={"searchQuery": query, "topK": 5},
            )
            facts.extend(r["content"]["text"] for r in records.get("memoryRecordSummaries", []))
        return facts

    def _events(self, actor_id: str, session_id: str) -> list[dict[str, Any]]:
        params = {
            "memoryId": self._memory_id,
            "actorId": actor_id,
            "sessionId": session_id,
            "includePayloads": True,
            "maxResults": 100,
        }
        events, page = [], self._client.list_events(**params)
        events.extend(page["events"])
        while page.get("nextToken"):
            page = self._client.list_events(**params, nextToken=page["nextToken"])
            events.extend(page["events"])
        return sorted(events, key=lambda event: event["eventTimestamp"])


def as_messages(turns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Turn Memory turns into model messages, merging neighbours that share a role."""
    messages: list[dict[str, Any]] = []
    for turn in turns:
        role = ROLE_FOR_MODEL[turn["role"]]
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"].append({"text": turn["text"]})
        else:
            messages.append({"role": role, "content": [{"text": turn["text"]}]})
    return messages


def _turns(event: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": item["conversational"]["role"], "text": item["conversational"]["content"]["text"]}
        for item in event.get("payload", [])
        if "conversational" in item and item["conversational"]["role"] in ROLE_FOR_MODEL
    ]
