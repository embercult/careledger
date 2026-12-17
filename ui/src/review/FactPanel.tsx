import { type FormEvent, useMemo, useState } from "react";
import type { FactView } from "../api/client";
import { GROUNDING_REASONS } from "../copy";
import { useShortcuts } from "./useShortcuts";

export const REJECT_REASONS = ["Not a test result", "Duplicate row", "Unreadable", "Other"];

interface Props {
  fact: FactView;
  busy: boolean;
  onVerify: (change?: { value: string; unit: string }) => void;
  onReject: (reason: string) => void;
  onSkip: () => void;
}

type Gate = { result?: string; reasons?: string[] };

export function FactPanel({ fact, busy, onVerify, onReject, onSkip }: Props) {
  const [mode, setMode] = useState<"view" | "edit" | "reject">("view");
  const [reason, setReason] = useState<string | null>(null);
  const grounded = (fact.gates["grounded"] ?? {}) as Gate;
  const unitGate = (fact.gates["unit_matches_evidence"] ?? {}) as Gate;
  const label = fact.label_text || fact.label_raw;
  const unit = fact.unit_text ?? fact.unit_raw ?? "";

  const keys = useMemo(() => ({
    Enter: () => onVerify(),
    e: () => setMode("edit"),
    r: () => setMode("reject"),
    s: () => onSkip(),
  }), [onVerify, onSkip]);
  useShortcuts(keys, mode === "view" && !busy);
  useShortcuts(useMemo(() => ({ Escape: () => setMode("view") }), []), mode !== "view");

  function saveEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    onVerify({ value: String(form.get("value") ?? "").trim(), unit: String(form.get("unit") ?? "").trim() });
  }

  return (
    <section className="fact-panel" aria-label="Extracted value">
      <p className="muted">Page {fact.page_no}</p>
      <h2>{label}</h2>
      <p className="value"><span>{fact.value_raw}</span> <span className="unit">{unit}</span>
        {fact.flag_raw && <span className="flag"> {fact.flag_raw}</span>}</p>
      {fact.range_raw && <p className="muted">Printed range: {fact.range_raw}</p>}

      {grounded.result === "fail" && (
        <div className="badge warn">
          <strong>We could not confirm this value on the page.</strong>
          <ul>{(grounded.reasons ?? []).map((r) => <li key={r}>{GROUNDING_REASONS[r] ?? r}</li>)}</ul>
          Check the highlighted page carefully before accepting it.
        </div>
      )}
      {unitGate.result === "fail" && (
        <div className="badge note">
          The model read the unit as “{fact.unit_raw}”; the page text says “{fact.unit_text}”.
        </div>
      )}

      {mode === "view" && (
        <div className="actions">
          <button className="primary" disabled={busy} onClick={() => onVerify()}>Correct <kbd>Enter</kbd></button>
          <button disabled={busy} onClick={() => setMode("edit")}>Edit <kbd>E</kbd></button>
          <button disabled={busy} onClick={() => setMode("reject")}>Reject <kbd>R</kbd></button>
          <button disabled={busy} onClick={onSkip}>Skip <kbd>S</kbd></button>
        </div>
      )}
      {mode === "edit" && (
        <form className="edit" onSubmit={saveEdit}>
          <label>Value<input name="value" defaultValue={fact.value_raw} autoFocus required /></label>
          <label>Unit<input name="unit" defaultValue={unit} /></label>
          <button className="primary" type="submit" disabled={busy}>Save correction <kbd>Enter</kbd></button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </form>
      )}
      {mode === "reject" && (
        <fieldset className="reject">
          <legend>Why reject this value?</legend>
          {REJECT_REASONS.map((r) => (
            <label key={r}><input type="radio" name="reason" value={r} onChange={() => setReason(r)} /> {r}</label>
          ))}
          <button className="primary" disabled={!reason || busy} onClick={() => reason && onReject(reason)}>Reject</button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </fieldset>
      )}
    </section>
  );
}
