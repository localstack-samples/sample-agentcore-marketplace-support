from stacklift.sse import EventBuffer, iter_sse_events


def test_parses_data_events_separated_by_blank_lines():
    lines = [b'data: {"type": "turn.started"}', b"", b'data: {"type": "usage"}', b""]
    assert [e["type"] for e in iter_sse_events(lines)] == ["turn.started", "usage"]


def test_joins_multi_line_data_and_ignores_comments():
    lines = [": keep-alive", 'data: {"type":', 'data: "error"}', ""]
    assert list(iter_sse_events(lines)) == [{"type": "error"}]


def test_yields_a_final_event_without_a_trailing_blank_line():
    assert list(iter_sse_events(['data: "done"'])) == ["done"]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_buffer_flushes_when_full():
    batches = []
    buffer = EventBuffer(batches.append, max_events=2, clock=FakeClock())
    for n in range(5):
        buffer.add({"n": n})
    buffer.flush()
    assert [len(batch) for batch in batches] == [2, 2, 1]


def test_buffer_flushes_when_the_oldest_event_is_too_old():
    batches, clock = [], FakeClock()
    buffer = EventBuffer(batches.append, max_events=10, max_wait_seconds=0.5, clock=clock)
    buffer.add({"n": 1})
    clock.now = 0.6
    buffer.add({"n": 2})
    assert batches == [[{"n": 1}, {"n": 2}]]
