export type TicketStatus =
  | "NEW"
  | "AGENT_WORKING"
  | "AWAITING_CUSTOMER"
  | "PENDING_APPROVAL"
  | "ESCALATED"
  | "HUMAN_HANDLING"
  | "RESOLVED"
  | "CLOSED";

export interface Ticket {
  ticket_id: string;
  display_id: string;
  subject: string;
  status: TicketStatus;
  order_id?: string;
  created_at: string;
  updated_at: string;
  csat?: { score: "up" | "down"; comment?: string };
  category?: string;
  sentiment?: string;
  assignee?: string;
  customer_id?: string;
  approval_id?: string;
  brief?: Brief;
  reopened_count?: number;
  linked_ticket_id?: string;
}

export interface Brief {
  summary: string;
  category: string;
  sentiment: "positive" | "neutral" | "negative";
  actions_tried?: string[];
  guardrails_hit?: string[];
  suggested_reply?: string;
}

export interface Approval {
  approval_id: string;
  action: "REFUND" | "GUARANTEE_CLAIM";
  amount: number;
  reason: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "CONSUMED";
  order_id: string;
  decided_by?: string;
  note?: string;
}

export interface TicketEvent {
  seq: number;
  ts: string;
  type: string;
  actor: string;
  visibility: "customer" | "staff";
  payload: Record<string, unknown>;
}

export interface Order {
  order_id: string;
  status: string;
  placed_at: string;
  delivered_at?: string;
  seller: string;
  fulfillment: "MARKETPLACE" | "SELLER";
  items: { title: string; qty: number; price: number }[];
  total: number;
}

export interface StaffTicketDetails {
  ticket: Ticket;
  customer: { customer_id: string; name: string; tier: string };
  approval?: Approval;
}

export interface Metrics {
  days: Record<string, Record<string, number>>;
  live: { pending_approvals: number; escalated: number; human_handling: number };
}
