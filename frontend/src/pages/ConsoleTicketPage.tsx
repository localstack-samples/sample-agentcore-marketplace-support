import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import BackLink from "../components/BackLink";
import { consoleApi } from "../api";
import ApprovalCard from "../components/ApprovalCard";
import BriefCard from "../components/BriefCard";
import StatusChip from "../components/StatusChip";
import Thread from "../components/Thread";
import Trace from "../components/Trace";
import { useEventLog, usePolling } from "../hooks";

export default function ConsoleTicketPage() {
  const { id = "" } = useParams();
  const { data: details, refresh } = usePolling(() => consoleApi.ticket(id), 3_000, [id]);
  const { events, poll } = useEventLog(id, consoleApi.events, 1_500);
  const [reply, setReply] = useState("");
  const [resolve, setResolve] = useState(true);
  const [error, setError] = useState<string>();
  const suggested = details?.ticket.brief?.suggested_reply ?? "";
  useEffect(() => {
    setReply((current) => current || suggested);
  }, [suggested]);
  if (!details) return <p className="muted">Loading…</p>;
  const { ticket, customer, approval } = details;
  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setError(undefined);
      await Promise.all([refresh(), poll()]);
    } catch (problem) {
      setError((problem as Error).message);
    }
  };
  return (
    <div className="stack">
      <div className="page-header">
        <BackLink to="/console">Queue</BackLink>
        <h1>
          {ticket.subject} <span className="muted mono">{ticket.display_id}</span>
        </h1>
        <div className="row">
          <StatusChip status={ticket.status} staff />
          <span>
            {customer.name} <span className="muted">({customer.tier})</span>
          </span>
          {ticket.order_id && <span className="mono">{ticket.order_id}</span>}
          {ticket.assignee && <span className="muted">Assigned to {ticket.assignee}</span>}
          <Link to={`/trace/${ticket.ticket_id}`} className="link">
            Open big-screen trace
          </Link>
        </div>
      </div>
      <div className="grid-2">
        <div className="stack">
          <div className="card">
            <h2>Conversation</h2>
            <Thread events={events} typing={ticket.status === "AGENT_WORKING"} viewer="staff" />
          </div>
          {ticket.status === "ESCALATED" && (
            <button className="btn btn-primary" onClick={() => act(() => consoleApi.claim(id))}>
              Take this ticket
            </button>
          )}
          {ticket.status === "HUMAN_HANDLING" && (
            <div className="card stack">
              <h2>Reply</h2>
              <textarea value={reply} onChange={(event) => setReply(event.target.value)} rows={4} />
              <label className="row">
                <input type="checkbox" checked={resolve} onChange={(event) => setResolve(event.target.checked)} />
                Resolve the ticket with this reply
              </label>
              <button className="btn btn-primary" onClick={() => act(() => consoleApi.reply(id, reply, resolve))} disabled={!reply}>
                Send reply
              </button>
            </div>
          )}
          {error && <div className="error">{error}</div>}
        </div>
        <div className="stack">
          {approval && <ApprovalCard approval={approval} onDecided={() => act(async () => undefined)} />}
          {ticket.brief && <BriefCard brief={ticket.brief} />}
          <div className="card trace-card">
            <h2>Agent trace</h2>
            <Trace events={events} />
          </div>
        </div>
      </div>
    </div>
  );
}
