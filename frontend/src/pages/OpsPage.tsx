import { consoleApi } from "../api";
import { usePolling } from "../hooks";
import type { Metrics } from "../types";

// Rough price per million tokens for the default model, used only for the estimate tile.
const INPUT_PRICE_PER_MILLION = 0.825;
const OUTPUT_PRICE_PER_MILLION = 4.125;
const OUTCOMES = [
  ["outcome_resolved", "Resolved by AI", "var(--status-success)"],
  ["outcome_awaiting_customer", "Asked the customer", "var(--status-info)"],
  ["outcome_pending_approval", "Sent for approval", "var(--status-warning)"],
  ["outcome_escalated", "Escalated", "var(--status-danger)"],
] as const;
// The tallest bar fills this share of the plot height, as in the Figma chart.
const TALLEST_BAR_SHARE = 0.85;

export default function OpsPage() {
  const { data: metrics, error } = usePolling(() => consoleApi.metrics(7), 5_000, []);
  if (!metrics) return <p className="muted">{error ?? "Loading…"}</p>;
  const today = metrics.days[Object.keys(metrics.days).sort().reverse()[0]] ?? {};
  return (
    <div className="stack">
      <h1>Ops dashboard</h1>
      <div className="kpis">{tiles(today, metrics).map(([label, value]) => <Tile key={label} label={label} value={value} />)}</div>
      <div className="card chart-card">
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
  const count = (day: string, name: string) => Number(metrics.days[day][name] ?? 0);
  const totals = days.map((day) => OUTCOMES.reduce((sum, [name]) => sum + count(day, name), 0));
  const scale = Math.max(1, ...totals) / TALLEST_BAR_SHARE;
  const columns = { gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` };
  return (
    <div className="chart">
      <div className="chart-plot" role="img" aria-label="Outcomes per day">
        <div className="chart-bars" style={columns}>
          {days.map((day, column) => (
            <div key={day} className="chart-bar" style={{ height: `${(totals[column] / scale) * 100}%` }}>
              {OUTCOMES.map(([name, , color]) => (
                <div key={name} className="chart-segment" style={{ flexGrow: count(day, name), background: color }} />
              ))}
            </div>
          ))}
        </div>
      </div>
      <div className="chart-axis" style={columns}>
        {days.map((day) => (
          <span key={day}>{day.slice(5)}</span>
        ))}
      </div>
      <div className="chart-legend">
        {OUTCOMES.map(([name, label, color]) => (
          <span key={name}>
            <span className="legend-swatch" style={{ background: color }} />
            <span className="chart-legend-label">{label}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

function percent(part: number, whole: number): string {
  return whole ? `${Math.round((part / whole) * 100)}%` : "—";
}
