import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type { FactView } from "../api/client";
import { GROUNDING_REASONS, whyReview } from "../copy";
import { useShortcuts } from "./useShortcuts";

export const REJECT_REASONS = ["Not a test result", "Duplicate row", "Unreadable", "Other"];
export type Change = { value?: string; unit?: string };

interface Props {
  fact: FactView;
  busy: boolean;
  onVerify: (change?: Change) => void;
  onReject: (reason: string) => void;
  onSkip: () => void;
}

type Gate = { result?: string; reasons?: string[]; page_text?: string };
const ESC = ["Escape"];
const SETTLE_MS = 300;  // ignore Enter just after a new value appears, so it is seen before it is accepted

export function FactPanel({ fact, busy, onVerify, onReject, onSkip }: Props) {
  const [mode, setMode] = useState<"view" | "edit" | "reject">("view");
  const [reason, setReason] = useState<string | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const shownAt = useRef(Date.now());
  const firstReason = useRef<HTMLInputElement>(null);
  const grounded = (fact.gates["grounded"] ?? {}) as Gate;
  const unitGate = (fact.gates["unit_matches_evidence"] ?? {}) as Gate;
  const label = fact.label_text || fact.label_raw;
  const unit = fact.unit_text ?? fact.unit_raw ?? "";
  // On a photo where OCR and the model read the unit differently, neither is the default: the person picks one.
  const disputedUnit = unitGate.result === "fail" && unitGate.page_text ? unitGate.page_text : null;

  useEffect(() => {
    if (mode === "reject") firstReason.current?.focus();
    if (mode !== "reject") setReason(null);
    if (mode !== "edit") setEditError(null);
  }, [mode]);

  const keys = useMemo(() => ({
    Enter: () => { if (!disputedUnit && Date.now() - shownAt.current >= SETTLE_MS) onVerify(); },
    e: () => setMode("edit"),
    r: () => setMode("reject"),
    s: () => onSkip(),
  }), [onVerify, onSkip, disputedUnit]);
  useShortcuts(keys, mode === "view" && !busy);
  useShortcuts(useMemo(() => ({ Escape: () => setMode("view") }), []), mode !== "view", ESC);

  function saveEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const value = String(form.get("value") ?? "").trim();
    const newUnit = String(form.get("unit") ?? "").trim();
    if (!value) {
      setEditError("Enter the value as printed on the page.");
      return;
    }
    const change: Change = {};
    if (value !== fact.value_raw) change.value = value;
    if (newUnit !== unit) change.unit = newUnit;
    onVerify(Object.keys(change).length ? change : undefined);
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
      {whyReview(fact.gates).length > 0 && (
        <div className="why">
          <p className="muted">Why this needs your review:</p>
          <ul aria-label="Why this needs your review">{whyReview(fact.gates).map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
      )}
      {unitGate.result === "fail" && (
        <div className="badge note">
          {unitGate.page_text
            ? <>The model read the unit as “{fact.unit_raw}”; the page text (OCR) reads “{unitGate.page_text}”.</>
            : <>The model read the unit as “{fact.unit_raw}”; the page text says “{fact.unit_text}”.</>}
        </div>
      )}

      {mode === "view" && (
        <div className="actions">
          {disputedUnit ? (
            <>
              <button disabled={busy} onClick={() => onVerify({ unit: fact.unit_raw ?? "" })}>Unit is “{fact.unit_raw}” (model)</button>
              <button disabled={busy} onClick={() => onVerify({ unit: disputedUnit })}>Unit is “{disputedUnit}” (page text)</button>
            </>
          ) : (
            <button className="primary" disabled={busy} onClick={() => onVerify()}>Matches the page <kbd>Enter</kbd></button>
          )}
          <button disabled={busy} onClick={() => setMode("edit")}>Edit <kbd>E</kbd></button>
          <button disabled={busy} onClick={() => setMode("reject")}>Reject <kbd>R</kbd></button>
          <button disabled={busy} onClick={onSkip}>Skip <kbd>S</kbd></button>
        </div>
      )}
      {mode === "edit" && (
        <form className="edit" onSubmit={saveEdit} noValidate>
          <label>Value<input name="value" defaultValue={fact.value_raw} autoFocus /></label>
          <label>Unit<input name="unit" defaultValue={unit} /></label>
          {editError && <p className="error" role="alert">{editError}</p>}
          <button className="primary" type="submit" disabled={busy}>Save correction <kbd>Enter</kbd></button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </form>
      )}
      {mode === "reject" && (
        <fieldset className="reject">
          <legend>Why reject this value?</legend>
          {REJECT_REASONS.map((r, i) => (
            <label key={r}>
              <input ref={i === 0 ? firstReason : undefined} type="radio" name="reason" value={r}
                     checked={reason === r} onChange={() => setReason(r)} /> {r}
            </label>
          ))}
          <button className="primary" disabled={!reason || busy} onClick={() => reason && onReject(reason)}>Reject</button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </fieldset>
      )}
    </section>
  );
}
