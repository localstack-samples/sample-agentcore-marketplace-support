import type { TicketEvent } from "../types";

const OUTCOME_CLASS: Record<string, string> = {
  RESOLVED: "chip-ok",
  AWAITING_CUSTOMER: "chip-AWAITING_CUSTOMER",
  PENDING_APPROVAL: "chip-warn",
  ESCALATED: "chip-bad",
};

export default function Trace({ events, bigScreen = false }: { events: TicketEvent[]; bigScreen?: boolean }) {
  const turnStarts = new Map(
    events.filter((e) => e.type === "turn.started").map((e) => [e.seq, Date.parse(e.ts)]),
  );
  let lastTurnStart = 0;
  return (
    <div className={`timeline ${bigScreen ? "big-screen" : ""}`}>
      {events.map((event) => {
        if (turnStarts.has(event.seq)) lastTurnStart = turnStarts.get(event.seq)!;
        return <TraceItem key={event.seq} event={event} turnStartedAt={lastTurnStart} />;
      })}
    </div>
  );
}

function TraceItem({ event, turnStartedAt }: { event: TicketEvent; turnStartedAt: number }) {
  const p = event.payload as Record<string, any>;
  switch (event.type) {
    case "turn.started":
      return (
        <div className="tl-turn">
          Agent turn · {p.kind} · {p.model_id} · {p.memory_events_loaded} memory turns loaded
        </div>
      );
    case "tool.call":
      return <Line kind="tool call" title={`${p.tool}(${formatArgs(p.args)})`} detail={p.args} />;
    case "tool.result":
      return (
        <Line
          kind="tool result"
          title={
            <>
              <span>{p.tool}</span>
              <span className={`chip ${resultClass(p.status)}`}>{p.status}</span>
              <span>
                {p.code}
                <span className="muted"> {p.latency_ms} ms</span>
              </span>
            </>
          }
          detail={p.summary}
        />
      );
    case "guardrail":
      return <Line kind="guardrail" title={`${p.code} on ${p.tool}`} detail={p.detail} className="tl-guardrail" />;
    case "guardrail.override":
      return (
        <Line
          kind="override"
          title={`Agent proposed ${p.proposed}, invoker applied ${p.applied}`}
          detail={p.reason}
          className="tl-override"
        />
      );
    case "model.text":
      return <Line kind="model" title={truncate(String(p.text), 120)} detail={p.text} />;
    case "memory.read":
    case "memory.write":
      return <Line kind="memory" title={`${event.type === "memory.read" ? "Read" : "Wrote"} ${p.count} ${p.role ?? "turns"}`} />;
    case "usage":
      return <Line kind="usage" title={`${p.input_tokens} tokens in, ${p.output_tokens} out`} />;
    case "turn.finished":
      return (
        <Line
          kind="finished"
          title={
            <>
              <span className={`chip ${OUTCOME_CLASS[p.outcome] ?? ""}`}>{p.outcome}</span>
              <span className="muted">after {p.turn_seconds ?? seconds(event.ts, turnStartedAt)} s</span>
            </>
          }
          detail={p.customer_message}
        />
      );
    case "status":
      return <Line kind="status" title={`${p.from} → ${p.to}${p.reason ? ` (${p.reason})` : ""}`} />;
    case "message":
      return <Line kind={event.actor === "customer" ? "customer" : event.actor} title={truncate(String(p.text), 140)} detail={p.text} />;
    case "error":
      return <Line kind="error" title={String(p.message ?? "error")} className="tl-error" />;
    case "notification.sent":
      return <Line kind="notify" title={`Notified the ${p.audience === "team" ? "support team" : "customer"}`} />;
    case "finish.reminder":
      return <Line kind="reminder" title="Reminded the model to call finish_turn" />;
    case "session.stopped":
      return <Line kind="session" title="Agent session stopped" />;
    case "approval.decided":
      return <Line kind="approval" title={`${event.actor.replace("human:", "")}: ${p.decision}`} detail={p.note} />;
    case "work.skipped":
      return <Line kind="skipped" title={`${p.kind} skipped while ${p.status}`} />;
    default:
      return <Line kind={event.type} title={truncate(JSON.stringify(p), 140)} />;
  }
}

interface LineProps {
  kind: string;
  title: React.ReactNode;
  detail?: unknown;
  className?: string;
}

function Line({ kind, title, detail, className = "" }: LineProps) {
  const body = detail === undefined || detail === "" ? undefined : typeof detail === "string" ? detail : JSON.stringify(detail, null, 2);
  return (
    <details className={`tl-item ${className}`}>
      <summary>
        <span className="tl-kind">{kind}</span>
        <span>{title}</span>
      </summary>
      {body && <pre>{body}</pre>}
    </details>
  );
}

function resultClass(status: string): string {
  if (["OK", "REFUNDED", "APPROVED"].includes(status)) return "chip-ok";
  if (status === "REQUIRES_APPROVAL" || status === "NOT_ALLOWED") return "chip-warn";
  return "chip-bad";
}

function formatArgs(args: Record<string, unknown> = {}): string {
  return Object.entries(args)
    .map(([name, value]) => `${name}=${typeof value === "object" ? "{…}" : String(value)}`)
    .join(", ");
}

function truncate(text: string, length: number): string {
  return text.length > length ? `${text.slice(0, length)}…` : text;
}

function seconds(ts: string, startedAt: number): string {
  return startedAt ? ((Date.parse(ts) - startedAt) / 1000).toFixed(1) : "?";
}
