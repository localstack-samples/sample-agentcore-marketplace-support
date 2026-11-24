import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { consoleApi } from "../api";
import StatusChip from "../components/StatusChip";
import { usePolling } from "../hooks";

const VIEWS = [
  ["PENDING_APPROVAL", "Pending approval"],
  ["ESCALATED", "Escalated"],
  ["MINE", "Mine"],
  ["OPEN", "All open"],
];

export default function QueuePage() {
  const [view, setView] = useState("PENDING_APPROVAL");
  const { data: tickets, error } = usePolling(() => consoleApi.queue(view), 5_000, [view]);
  const navigate = useNavigate();
  return (
    <div className="stack">
      <h1>Support queue</h1>
      <div className="tabs">
        {VIEWS.map(([key, label]) => (
          <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}>
            {label}
          </button>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
      <div className="card">
        <table className="list queue-table">
          <thead>
            <tr>
              <th>Ticket</th>
              <th>Subject</th>
              <th>Status</th>
              <th>Category</th>
              <th>Sentiment</th>
              <th>Age</th>
            </tr>
          </thead>
          <tbody>
            {(tickets ?? []).map((ticket) => (
              <tr key={ticket.ticket_id} className="clickable" onClick={() => navigate(`/console/tickets/${ticket.ticket_id}`)}>
                <td className="mono">{ticket.display_id}</td>
                <td>{ticket.subject}</td>
                <td>
                  <StatusChip status={ticket.status} staff />
                </td>
                <td>{ticket.category ?? "—"}</td>
                <td>{ticket.sentiment ?? "—"}</td>
                <td className="muted">{age(ticket.created_at)}</td>
              </tr>
            ))}
            {tickets?.length === 0 && (
              <tr>
                <td className="muted">Nothing here.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function age(created: string): string {
  const minutes = Math.round((Date.now() - Date.parse(created)) / 60_000);
  if (minutes < 60) return `${minutes} min`;
  if (minutes < 48 * 60) return `${Math.round(minutes / 60)} h`;
  return `${Math.round(minutes / 1440)} d`;
}
