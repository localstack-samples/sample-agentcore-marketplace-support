import type { TicketEvent } from "../types";

function when(ts: string): string {
  return new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

interface Props {
  events: TicketEvent[];
  typing: boolean;
  viewer: "customer" | "staff";
}

export default function Thread({ events, typing, viewer }: Props) {
  const visible = events.filter((event) => event.type === "message" || event.type === "notice");
  return (
    <div className="thread">
      {visible.map((event) =>
        event.type === "notice" ? (
          <div key={event.seq} className="notice">
            {String(event.payload.text)}
          </div>
        ) : (
          <Bubble key={event.seq} event={event} viewer={viewer} />
        ),
      )}
      {typing && (
        <div className="typing" aria-live="polite">
          StackLift AI is working<span>.</span>
          <span>.</span>
          <span>.</span>
        </div>
      )}
    </div>
  );
}

function Bubble({ event, viewer }: { event: TicketEvent; viewer: Props["viewer"] }) {
  const isCustomer = event.actor === "customer";
  const isHuman = event.actor.startsWith("human:");
  const kind = isCustomer ? "customer" : isHuman ? "human" : "ai";
  return (
    <div className={`bubble bubble-${kind}`}>
      <div className="bubble-meta">
        {kind === "ai" && <span className="ai-badge">AI assistant</span>}
        {isHuman && <strong>{event.actor.slice(6)} · StackLift support</strong>}
        {isCustomer && <span>{viewer === "customer" ? "You" : "Customer"}</span>}
        <span>{when(event.ts)}</span>
      </div>
      <div className="bubble-text">{String(event.payload.text)}</div>
    </div>
  );
}
