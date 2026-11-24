import type { Brief } from "../types";

export default function BriefCard({ brief }: { brief: Brief }) {
  return (
    <div className="card stack">
      <div className="row">
        <h2>AI brief</h2>
        <span className="chip">{brief.category}</span>
        <span className={`chip ${brief.sentiment === "negative" ? "chip-bad" : brief.sentiment === "positive" ? "chip-ok" : ""}`}>
          {brief.sentiment}
        </span>
      </div>
      <p>{brief.summary}</p>
      {!!brief.actions_tried?.length && <List title="Actions tried" items={brief.actions_tried} />}
      {!!brief.guardrails_hit?.length && <List title="Guardrails hit" items={brief.guardrails_hit} />}
      {brief.suggested_reply && (
        <div className="brief-section">
          <div className="note">Suggested reply</div>
          <em className="brief-reply">{brief.suggested_reply}</em>
        </div>
      )}
    </div>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="brief-section">
      <div className="note">{title}</div>
      <ul className="brief-list">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
