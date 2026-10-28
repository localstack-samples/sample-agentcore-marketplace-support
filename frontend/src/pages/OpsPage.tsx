import { consoleApi } from "../api";
import { usePolling } from "../hooks";
import type { Metrics } from "../types";

// Rough price per million tokens for the default model, used only for the estimate tile.
const INPUT_PRICE_PER_MILLION = 0.825;
const OUTPUT_PRICE_PER_MILLION = 4.125;
const OUTCOMES = [
  ["outcome_resolved", "Resolved by AI", "var(--ok)"],
  ["outcome_awaiting_customer", "Asked the customer", "var(--info)"],
  ["outcome_pending_approval", "Sent for approval", "var(--warn)"],
  ["outcome_escalated", "Escalated", "var(--danger)"],
] as const;

export default function OpsPage() {
  const { data: metrics, error } = usePolling(() => consoleApi.metrics(7), 5_000, []);
  if (!metrics) return <p className="muted">{error ?? "Loading…"}</p>;
  const today = metrics.days[Object.keys(metrics.days).sort().reverse()[0]] ?? {};
  return (
    <div className="stack">
      <h1>Ops dashboard</h1>
      <div className="kpis">{tiles(today, metrics).map(([label, value]) => <Tile key={label} label={label} value={value} />)}</div>
      <div className="card">
        <h2>Outcomes per day</h2>
        <OutcomeChart metrics={metrics} />
      </div>
    </div>
  );
}

function tiles(today: Record<string, number>, metrics: Metrics): [string, string][] {
  const n = (name: string) => Number(today[name] ?? 0);
  const outcomes = OUTCOMES.reduce((sum, [name]) => sum + n(name), 0);
  const tickets = n("tickets_created");
  const cost = (n("input_tokens") * INPUT_PRICE_PER_MILLION + n("output_tokens") * OUTPUT_PRICE_PER_MILLION) / 1e6;
  const ratings = n("csat_up") + n("csat_down");
  return [
    ["Tickets today", String(tickets)],
    ["Auto-resolve rate", percent(n("outcome_resolved"), outcomes)],
    ["Escalation rate", percent(n("outcome_escalated"), outcomes)],
    ["Pending approvals", String(metrics.live.pending_approvals)],
    ["Avg. time to first AI reply", n("first_responses") ? `${Math.round(n("first_response_seconds") / n("first_responses"))} s` : "—"],
    ["CSAT", ratings ? percent(n("csat_up"), ratings) : "—"],
    ["Guardrail overrides", String(n("guardrail_overrides"))],
    ["Tokens per ticket", tickets ? String(Math.round((n("input_tokens") + n("output_tokens")) / tickets)) : "—"],
    ["Est. model cost per ticket", tickets ? `$${(cost / tickets).toFixed(3)}` : "—"],
  ];
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="card kpi">
      <div className="value">{value}</div>
      <div className="label">{label}</div>
    </div>
  );
}

function OutcomeChart({ metrics }: { metrics: Metrics }) {
  const days = Object.keys(metrics.days).sort();
  const totals = days.map((day) => OUTCOMES.reduce((sum, [name]) => sum + Number(metrics.days[day][name] ?? 0), 0));
  const max = Math.max(1, ...totals);
  const barWidth = 100 / days.length;
  return (
    <div>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" style={{ width: "100%", height: 180 }} role="img" aria-label="Outcomes per day">
        {days.map((day, column) => {
          let y = 40;
          return OUTCOMES.map(([name, , color]) => {
            const height = (Number(metrics.days[day][name] ?? 0) / max) * 38;
            y -= height;
            return <rect key={`${day}-${name}`} x={column * barWidth + barWidth * 0.2} width={barWidth * 0.6} y={y} height={height} fill={color} />;
          });
        })}
      </svg>
      <div className="row muted" style={{ justifyContent: "space-between", fontSize: 12 }}>
        {days.map((day) => (
          <span key={day}>{day.slice(5)}</span>
        ))}
      </div>
      <div className="row" style={{ fontSize: 12.5, marginTop: 8 }}>
        {OUTCOMES.map(([name, label, color]) => (
          <span key={name} className="row" style={{ gap: 4 }}>
            <span style={{ width: 10, height: 10, background: color, display: "inline-block", borderRadius: 2 }} />
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}

function percent(part: number, whole: number): string {
  return whole ? `${Math.round((part / whole) * 100)}%` : "—";
}
