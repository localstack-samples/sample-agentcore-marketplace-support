const LABELS: Record<string, string> = {
  NEW: "New",
  AGENT_WORKING: "AI working",
  AWAITING_CUSTOMER: "Waiting for you",
  PENDING_APPROVAL: "Under review",
  ESCALATED: "With support team",
  HUMAN_HANDLING: "Support agent",
  RESOLVED: "Resolved",
  CLOSED: "Closed",
};

export default function StatusChip({ status, staff = false }: { status: string; staff?: boolean }) {
  const label = staff ? status.replace(/_/g, " ").toLowerCase() : (LABELS[status] ?? status);
  return <span className={`chip chip-${status}`}>{label}</span>;
}
