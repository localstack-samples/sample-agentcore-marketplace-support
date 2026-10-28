"""Writes to the agent's conversation memory from outside the agent (staff replies and
customer messages while staff own the ticket), so the agent knows them on its next turn."""

from datetime import UTC, datetime


class MemoryLog:
    def __init__(self, client, memory_id: str):
        self._client = client
        self._memory_id = memory_id

    def append(self, ticket: dict, text: str, role: str) -> None:
        self._client.create_event(
            memoryId=self._memory_id,
            actorId=ticket["customer_id"],
            sessionId=ticket["ticket_id"],
            eventTimestamp=datetime.now(UTC),
            payload=[{"conversational": {"content": {"text": text}, "role": role}}],
        )
