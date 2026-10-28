"""Server-sent events: parsing the runtime stream and batching writes."""

import json
import time
from collections.abc import Callable, Iterable, Iterator
from typing import Any


def iter_sse_events(lines: Iterable[bytes | str]) -> Iterator[Any]:
    """Yield the JSON value of each `data:` event. Events end at a blank line."""
    data_lines: list[str] = []
    for raw in lines:
        line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        line = line.rstrip("\r\n")
        if line.startswith("data:"):
            data_lines.append(line[5:].removeprefix(" "))
        elif not line and data_lines:
            yield json.loads("\n".join(data_lines))
            data_lines = []
    if data_lines:
        yield json.loads("\n".join(data_lines))


class EventBuffer:
    """Collects events and flushes them every max_events items or max_wait_seconds."""

    def __init__(
        self,
        flush: Callable[[list[dict[str, Any]]], None],
        max_events: int = 10,
        max_wait_seconds: float = 0.5,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._flush = flush
        self._max_events = max_events
        self._max_wait = max_wait_seconds
        self._clock = clock
        self._pending: list[dict[str, Any]] = []
        self._first_added_at = 0.0

    def add(self, event: dict[str, Any]) -> None:
        if not self._pending:
            self._first_added_at = self._clock()
        self._pending.append(event)
        if self._is_due():
            self.flush()

    def flush(self) -> None:
        if self._pending:
            batch, self._pending = self._pending, []
            self._flush(batch)

    def _is_due(self) -> bool:
        too_many = len(self._pending) >= self._max_events
        too_old = self._clock() - self._first_added_at >= self._max_wait
        return too_many or too_old
