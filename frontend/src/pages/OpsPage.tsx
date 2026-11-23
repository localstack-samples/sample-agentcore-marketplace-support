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
// Plot geometry in viewBox units (0–40): four gridlines above a baseline, as in the Figma chart.
const PLOT_TOP = 1.8;
const BASELINE = 38.2;
const GRIDLINES = [PLOT_TOP, 10.9, 20, 29.1];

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
  const totals = days.map((day) => OUTCOMES.reduce((sum, [name]) => sum + Number(metrics.days[day][name] ?? 0), 0));
  const max = Math.max(1, ...totals);
  const barWidth = 100 / days.length;
  return (
    <div>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" className="chart-plot" role="img" aria-label="Outcomes per day">
        {GRIDLINES.map((y) => (
          <line key={y} x1={0} x2={100} y1={y} y2={y} className="chart-gridline" vectorEffect="non-scaling-stroke" />
        ))}
        {days.map((day, column) => {
          let y = BASELINE;
          return OUTCOMES.map(([name, , color]) => {
            const height = (Number(metrics.days[day][name] ?? 0) / max) * (BASELINE - PLOT_TOP);
            y -= height;
            return <rect key={`${day}-${name}`} x={column * barWidth + barWidth * 0.2} width={barWidth * 0.6} y={y} height={height} fill={color} />;
          });
        })}
        <line x1={0} x2={100} y1={BASELINE} y2={BASELINE} className="chart-baseline" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="chart-axis">
        {days.map((day) => (
          <span key={day}>{day.slice(5)}</span>
        ))}
      </div>
      <div className="chart-legend">
        {OUTCOMES.map(([name, label, color]) => (
          <span key={name}>
            <span className="legend-swatch" style={{ background: color }} />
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
