import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { portal } from "../api";
import { usePolling } from "../hooks";

export default function NewTicketPage() {
  const [params] = useSearchParams();
  const [orderId, setOrderId] = useState(params.get("order") ?? "");
  const [subject, setSubject] = useState(params.get("order") ? `Help with order ${params.get("order")}` : "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string>();
  const [sending, setSending] = useState(false);
  const { data: orders } = usePolling(portal.orders, 600_000, []);
  const navigate = useNavigate();
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSending(true);
    try {
      const ticket = await portal.open(subject, message, orderId || undefined);
      navigate(`/tickets/${ticket.ticket_id}`);
    } catch (problem) {
      setError((problem as Error).message);
      setSending(false);
    }
  };
  return (
    <form className="card stack" onSubmit={submit} style={{ maxWidth: 640 }}>
      <h1>How can we help?</h1>
      <label className="field">
        <span>Order (optional)</span>
        <select value={orderId} onChange={(event) => setOrderId(event.target.value)}>
          <option value="">No specific order</option>
          {(orders ?? []).map((order) => (
            <option key={order.order_id} value={order.order_id}>
              {order.order_id} · {order.items[0]?.title}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>Subject</span>
        <input value={subject} onChange={(event) => setSubject(event.target.value)} required />
      </label>
      <label className="field">
        <span>Message</span>
        <textarea value={message} onChange={(event) => setMessage(event.target.value)} required rows={5} />
      </label>
      <button className="btn btn-primary" type="submit" disabled={sending}>
        Send
      </button>
      {error && <div className="error">{error}</div>}
    </form>
  );
}
