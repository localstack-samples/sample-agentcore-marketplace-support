import { validIdToken } from "./auth";
import { config } from "./config";
import type { Approval, Metrics, Order, StaffTicketDetails, Ticket, TicketEvent } from "./types";

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${config().apiUrl.replace(/\/$/, "")}${path}`, {
    method,
    headers: { Authorization: `Bearer ${await validIdToken()}`, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.message ?? `Request failed (${response.status}).`);
  return payload as T;
}

export const portal = {
  orders: () => request<Order[]>("GET", "/me/orders"),
  tickets: () => request<Ticket[]>("GET", "/tickets"),
  ticket: (id: string) => request<Ticket>("GET", `/tickets/${id}`),
  events: (id: string, after: number) => request<TicketEvent[]>("GET", `/tickets/${id}/events?after=${after}`),
  open: (subject: string, message: string, orderId?: string) =>
    request<Ticket>("POST", "/tickets", { subject, message, order_id: orderId }),
  reply: (id: string, message: string) =>
    request<{ routed_to: string; ticket: Ticket }>("POST", `/tickets/${id}/messages`, { message }),
  askForHuman: (id: string) => request<Ticket>("POST", `/tickets/${id}/human`),
  rate: (id: string, score: "up" | "down") => request<Ticket>("POST", `/tickets/${id}/csat`, { score }),
};

export const consoleApi = {
  queue: (view: string) => request<Ticket[]>("GET", `/console/queue?status=${view}`),
  ticket: (id: string) => request<StaffTicketDetails>("GET", `/console/tickets/${id}`),
  events: (id: string, after: number) =>
    request<TicketEvent[]>("GET", `/console/tickets/${id}/events?after=${after}`),
  claim: (id: string) => request<Ticket>("POST", `/console/tickets/${id}/claim`),
  reply: (id: string, message: string, resolve: boolean) =>
    request<Ticket>("POST", `/console/tickets/${id}/reply`, { message, resolve }),
  decide: (approvalId: string, decision: "APPROVE" | "REJECT", note: string) =>
    request<Approval>("POST", `/console/approvals/${approvalId}`, { decision, note }),
  metrics: (days: number) => request<Metrics>("GET", `/console/metrics?days=${days}`),
};
