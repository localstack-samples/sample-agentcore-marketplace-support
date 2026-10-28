import { useCallback, useEffect, useRef, useState } from "react";
import type { TicketEvent } from "./types";

export function usePolling<T>(load: () => Promise<T>, intervalMs: number, deps: unknown[]) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const refresh = useCallback(async () => {
    try {
      setData(await load());
      setError(undefined);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, deps);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, intervalMs);
    return () => clearInterval(timer);
  }, [refresh, intervalMs]);
  return { data, error, refresh };
}

/** Keeps every event of a ticket, fetching only the ones after the last seen sequence number. */
export function useEventLog(
  ticketId: string,
  fetchAfter: (id: string, after: number) => Promise<TicketEvent[]>,
  intervalMs: number,
) {
  const [events, setEvents] = useState<TicketEvent[]>([]);
  const lastSeq = useRef(0);
  const polling = useRef(false);
  const poll = useCallback(async () => {
    // A slow response must not overlap the next poll, or both would add the same events.
    if (polling.current) return;
    polling.current = true;
    try {
      const fresh = await fetchAfter(ticketId, lastSeq.current);
      if (fresh.length === 0) return;
      lastSeq.current = Math.max(lastSeq.current, ...fresh.map((event) => event.seq));
      setEvents((known) => {
        const seen = new Set(known.map((event) => event.seq));
        return [...known, ...fresh.filter((event) => !seen.has(event.seq))];
      });
    } finally {
      polling.current = false;
    }
  }, [ticketId, fetchAfter]);
  useEffect(() => {
    lastSeq.current = 0;
    setEvents([]);
  }, [ticketId]);
  useEffect(() => {
    poll();
    const timer = setInterval(poll, intervalMs);
    return () => clearInterval(timer);
  }, [poll, intervalMs]);
  return { events, poll };
}
