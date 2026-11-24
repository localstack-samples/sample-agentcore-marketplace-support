import { Link, useNavigate } from "react-router-dom";
import { portal } from "../api";
import StatusChip from "../components/StatusChip";
import { usePolling } from "../hooks";

export default function TicketsPage() {
  const { data: tickets, error } = usePolling(portal.tickets, 10_000, []);
  const navigate = useNavigate();
  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1>My tickets</h1>
        <Link className="btn btn-primary" to="/tickets/new">
          New ticket
        </Link>
      </div>
      {error && <div className="error">{error}</div>}
      <div className="card">
        <table className="list tickets-table">
          <tbody>
            {(tickets ?? []).map((ticket) => (
              <tr key={ticket.ticket_id} className="clickable" onClick={() => navigate(`/tickets/${ticket.ticket_id}`)}>
                <td className="mono">{ticket.display_id}</td>
                <td>{ticket.subject}</td>
                <td>
                  <StatusChip status={ticket.status} />
                </td>
                <td className="muted">{new Date(ticket.updated_at).toLocaleString()}</td>
              </tr>
            ))}
            {tickets?.length === 0 && (
              <tr>
                <td className="muted">No tickets yet.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
