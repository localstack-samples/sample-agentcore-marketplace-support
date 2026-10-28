"""Trace events streamed to the invoker. Staff see them in the live trace view."""

from typing import Any


def trace_event(event_type: str, **fields: Any) -> dict[str, Any]:
    return {"type": event_type, **fields}


class TraceRecorder:
    """Collects events raised inside tools until the turn loop streams them out."""

    def __init__(self):
        self._pending: list[dict[str, Any]] = []

    def emit(self, event_type: str, **fields: Any) -> None:
        self._pending.append(trace_event(event_type, **fields))

    def drain(self) -> list[dict[str, Any]]:
        events, self._pending = self._pending, []
        return events
