import type { Brief } from "../types";

export default function BriefCard({ brief }: { brief: Brief }) {
  return (
    <div className="card stack">
      <div className="row">
        <h2 style={{ margin: 0 }}>AI brief</h2>
        <span className="chip">{brief.category}</span>
        <span className={`chip ${brief.sentiment === "negative" ? "chip-bad" : brief.sentiment === "positive" ? "chip-ok" : ""}`}>
          {brief.sentiment}
        </span>
      </div>
      <p style={{ margin: 0 }}>{brief.summary}</p>
      {!!brief.actions_tried?.length && <List title="Actions tried" items={brief.actions_tried} />}
      {!!brief.guardrails_hit?.length && <List title="Guardrails hit" items={brief.guardrails_hit} />}
      {brief.suggested_reply && (
        <div>
          <div className="muted">Suggested reply</div>
          <em>{brief.suggested_reply}</em>
        </div>
      )}
    </div>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <div className="muted">{title}</div>
      <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
