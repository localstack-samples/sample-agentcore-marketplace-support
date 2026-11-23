import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import BackLink from "../components/BackLink";
import { portal } from "../api";
import StatusChip from "../components/StatusChip";
import Thread from "../components/Thread";
import { useEventLog, usePolling } from "../hooks";

const BUSY = ["NEW", "AGENT_WORKING"];

export default function ThreadPage() {
  const { id = "" } = useParams();
  const { data: ticket, refresh } = usePolling(() => portal.ticket(id), 2_000, [id]);
  const busy = !ticket || BUSY.includes(ticket.status);
  const { events, poll } = useEventLog(id, portal.events, busy ? 1_500 : 10_000);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string>();
  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setError(undefined);
      await Promise.all([refresh(), poll()]);
    } catch (problem) {
      setError((problem as Error).message);
    }
  };
  const send = (event: FormEvent) => {
    event.preventDefault();
    act(() => portal.reply(id, message)).then(() => setMessage(""));
  };
  if (!ticket) return <p className="muted">Loading…</p>;
  const canRate = ["RESOLVED", "CLOSED"].includes(ticket.status) && !ticket.csat;
  const withStaff = ["ESCALATED", "HUMAN_HANDLING"].includes(ticket.status);
  return (
    <div className="stack" style={{ maxWidth: 960 }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <div>
          <BackLink to="/tickets">My tickets</BackLink>
          <h1 style={{ margin: "0 0 8px" }}>
            {ticket.subject} <span className="muted mono">{ticket.display_id}</span>
          </h1>
          <StatusChip status={ticket.status} />
        </div>
        <button className="btn btn-md" disabled={withStaff} onClick={() => act(() => portal.askForHuman(id))}>
          Talk to a human
        </button>
      </div>
      <div className="card">
        <Thread events={events} typing={busy} viewer="customer" />
      </div>
      {canRate && (
        <div className="card row">
          Did we solve your problem?
          <button className="btn" onClick={() => act(() => portal.rate(id, "up"))}>
            👍 Yes
          </button>
          <button className="btn" onClick={() => act(() => portal.rate(id, "down"))}>
            👎 No
          </button>
        </div>
      )}
      <form className="card stack" onSubmit={send}>
        <textarea
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          placeholder={busy ? "The assistant is working. Your message will wait until it finishes." : "Write a reply"}
          required
        />
        <div className="row">
          <button className="btn btn-primary" type="submit">
            Send
          </button>
          {ticket.csat && <span className="muted">Thanks for your rating.</span>}
        </div>
        {error && <div className="error">{error}</div>}
      </form>
    </div>
  );
}
