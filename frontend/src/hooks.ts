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
  const poll = useCallback(async () => {
    const fresh = await fetchAfter(ticketId, lastSeq.current);
    if (fresh.length === 0) return;
    lastSeq.current = fresh[fresh.length - 1].seq;
    setEvents((known) => [...known, ...fresh]);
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
