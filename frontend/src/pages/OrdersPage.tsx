import { useNavigate } from "react-router-dom";
import { portal } from "../api";
import StatusChip from "../components/StatusChip";
import { usePolling } from "../hooks";

export default function OrdersPage() {
  const { data: orders, error } = usePolling(portal.orders, 60_000, []);
  const navigate = useNavigate();
  return (
    <div className="stack">
      <h1>My orders</h1>
      {error && <div className="error">{error}</div>}
      <div className="card">
        <table className="list orders-table">
          <thead>
            <tr>
              <th>Order</th>
              <th>Items</th>
              <th>Sold by</th>
              <th>Status</th>
              <th>Total</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {(orders ?? []).map((order) => (
              <tr key={order.order_id}>
                <td className="mono">{order.order_id}</td>
                <td>{order.items.map((item) => item.title).join(", ")}</td>
                <td>
                  <div>{order.seller}</div>
                  {order.fulfillment === "SELLER" && <div className="muted">Shipped by seller</div>}
                </td>
                <td>
                  <StatusChip status={order.status} staff />
                </td>
                <td>${order.total.toFixed(2)}</td>
                <td>
                  <button className="btn" onClick={() => navigate(`/tickets/new?order=${order.order_id}`)}>
                    Get help
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
