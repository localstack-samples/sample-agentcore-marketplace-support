import { useState } from "react";
import { consoleApi } from "../api";
import type { Approval } from "../types";

export default function ApprovalCard({ approval, onDecided }: { approval: Approval; onDecided: () => void }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string>();
  const decide = async (decision: "APPROVE" | "REJECT") => {
    try {
      await consoleApi.decide(approval.approval_id, decision, note);
      onDecided();
    } catch (problem) {
      setError((problem as Error).message);
    }
  };
  const pending = approval.status === "PENDING";
  return (
    <div className="card stack" style={{ borderColor: pending ? "var(--signal)" : undefined }}>
      <div className="row">
        <h2 style={{ margin: 0 }}>Approval needed</h2>
        <span className={`chip ${pending ? "chip-warn" : "chip-ok"}`}>{approval.status}</span>
      </div>
      <div>
        <strong>{approval.action === "REFUND" ? "Refund" : "Buyer guarantee claim"}</strong> of{" "}
        <strong>${Number(approval.amount).toFixed(2)}</strong> on order {approval.order_id}
      </div>
      <div className="muted">Reason: {approval.reason}</div>
      {pending ? (
        <>
          <label className="field">
            Note for the agent
            <input value={note} onChange={(event) => setNote(event.target.value)} placeholder="Optional" />
          </label>
          <div className="row">
            <button className="btn btn-primary" onClick={() => decide("APPROVE")}>
              Approve
            </button>
            <button className="btn btn-danger" onClick={() => decide("REJECT")}>
              Reject
            </button>
          </div>
        </>
      ) : (
        approval.decided_by && <div className="muted">Decided by {approval.decided_by}{approval.note ? `: ${approval.note}` : ""}</div>
      )}
      {error && <div className="error">{error}</div>}
    </div>
  );
}
