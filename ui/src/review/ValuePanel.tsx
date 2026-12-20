import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type { ValueView } from "../api/client";
import { GROUNDING_REASONS, whyReview } from "../copy";
import { useShortcuts } from "./useShortcuts";

export type RejectReason = "not_a_test_result" | "duplicate_row" | "unreadable" | "other";
export const REJECT_REASONS: [code: RejectReason, label: string][] = [
  ["not_a_test_result", "Not a test result"], ["duplicate_row", "Duplicate row"], ["unreadable", "Unreadable"],
  ["other", "Other"],
];
export type Change = { value?: string; unit?: string; confirm?: boolean; keep_previous?: boolean; collection_date?: string };

interface Props {
  reportValue: ValueView;
  busy: boolean;
  onVerify: (change?: Change) => void;
  onReject: (reason: RejectReason) => void;
  onSkip: () => void;
}

type Gate = { result?: string; reasons?: string[]; page_text?: string };
const ESC = ["Escape"];
const SETTLE_MS = 300;  // ignore Enter just after a new value appears, so it is seen before it is accepted

export function ValuePanel({ reportValue, busy, onVerify, onReject, onSkip }: Props) {
  const [mode, setMode] = useState<"view" | "edit" | "reject">("view");
  const [reason, setReason] = useState<RejectReason | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const [collectionDate, setCollectionDate] = useState<string>(reportValue.collection_date ?? "");
  const shownAt = useRef(Date.now());
  const firstReason = useRef<HTMLInputElement>(null);
  const grounded = (reportValue.gates["grounded"] ?? {}) as Gate;
  const unitGate = (reportValue.gates["unit_matches_evidence"] ?? {}) as Gate;
  // an amendment's changed value: verifying replaces the earlier report's value, unless it is a separate test
  const replaces = String((reportValue.gates["grouping_certain"] as { detail?: string } | undefined)?.detail ?? "")
    .includes("verifying replaces");
  const label = reportValue.label_text || reportValue.label_raw;
  const unit = reportValue.unit_text ?? reportValue.unit_raw ?? "";
  // On a photo where OCR and the model read the unit differently, neither is the default: the person picks one.
  const disputedUnit = unitGate.result === "fail" && unitGate.page_text ? unitGate.page_text : null;
  const hasHighlight = reportValue.has_highlight !== false && reportValue.bbox !== null;
  const needsDate = Boolean(reportValue.needs_collection_date);
  const dateMissing = needsDate && !collectionDate.trim();
  const canVerify = hasHighlight && !dateMissing;

  function withDate(change?: Change): Change | undefined {
    if (!needsDate) return change;
    return { ...(change ?? {}), collection_date: collectionDate.trim() };
  }

  useEffect(() => {
    if (mode === "reject") firstReason.current?.focus();
    if (mode !== "reject") setReason(null);
    if (mode !== "edit") setEditError(null);
  }, [mode]);

  const keys = useMemo(() => ({
    Enter: () => { if (canVerify && !disputedUnit && Date.now() - shownAt.current >= SETTLE_MS) onVerify(withDate()); },
    e: () => { if (hasHighlight) setMode("edit"); },
    r: () => setMode("reject"),
    s: () => onSkip(),
  }), [onVerify, onSkip, disputedUnit, canVerify, hasHighlight, needsDate, collectionDate]);
  useShortcuts(keys, mode === "view" && !busy);
  useShortcuts(useMemo(() => ({ Escape: () => setMode("view") }), []), mode !== "view", ESC);

  function saveEdit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (dateMissing) {
      setEditError("Enter the report's collection date first.");
      return;
    }
    const form = new FormData(e.currentTarget);
    const value = String(form.get("value") ?? "").trim();
    const newUnit = String(form.get("unit") ?? "").trim();
    if (!value) {
      setEditError("Enter the value as printed on the page.");
      return;
    }
    const change: Change = {};
    if (value !== reportValue.value_raw) change.value = value;
    if (newUnit !== unit) change.unit = newUnit;
    onVerify(withDate(Object.keys(change).length ? change : undefined));
  }

  return (
    <section className="value-panel" aria-label="Extracted value">
      <p className="eyebrow">Page {reportValue.page_no}</p>
      <h2>{label}</h2>
      <p className="value"><span className="value-num">{reportValue.value_raw}</span> <span className="unit">{unit}</span>
        {reportValue.flag_raw && <span className="flag"> {reportValue.flag_raw}</span>}</p>
      {reportValue.range_raw && <p className="range-line">Printed range: {reportValue.range_raw}</p>}

      {grounded.result === "fail" && (
        <div className="badge warn">
          <strong>We could not confirm this value on the page.</strong>
          <ul>{(grounded.reasons ?? []).map((r) => <li key={r}>{GROUNDING_REASONS[r] ?? r}</li>)}</ul>
          Check the highlighted page carefully before accepting it.
        </div>
      )}
      {reportValue.printed_times > 1 && (
        <p className="hint">This test is printed {reportValue.printed_times} times on this page (an older column, or
          another unit): check this is the current result.</p>
      )}
      {whyReview(reportValue.gates).length > 0 && (
        <div className="why">
          <p className="muted">Why this needs your review:</p>
          <ul aria-label="Why this needs your review">{whyReview(reportValue.gates).map((t) => <li key={t}>{t}</li>)}</ul>
        </div>
      )}
      {unitGate.result === "fail" && (
        <div className="badge note">
          {unitGate.page_text
            ? <>The model read the unit as “{reportValue.unit_raw}”; the page text (OCR) reads “{unitGate.page_text}”.</>
            : <>The model read the unit as “{reportValue.unit_raw}”; the page text says “{reportValue.unit_text}”.</>}
        </div>
      )}

      {!hasHighlight && (
        <div className="badge warn">
          <strong>No highlighted spot on the page.</strong> This value cannot be verified into the doctor brief; reject it instead.
        </div>
      )}
      {hasHighlight && needsDate && (
        <div className="badge note date-prompt">
          <label>
            Collection date (once for this report)
            <input type="date" value={collectionDate} onChange={(e) => setCollectionDate(e.target.value)} />
          </label>
        </div>
      )}

      {mode === "view" && (
        <div className="actions">
          {hasHighlight && (disputedUnit ? (
            <>
              <button disabled={busy || dateMissing} onClick={() => onVerify(withDate({ unit: reportValue.unit_raw ?? "" }))}>Unit is “{reportValue.unit_raw}” (model)</button>
              <button disabled={busy || dateMissing} onClick={() => onVerify(withDate({ unit: disputedUnit }))}>Unit is “{disputedUnit}” (page text)</button>
            </>
          ) : (
            <button className="primary" disabled={busy || dateMissing} onClick={() => onVerify(withDate())}>Matches the page <kbd>Enter</kbd></button>
          ))}
          {hasHighlight && replaces && (
            <button disabled={busy || dateMissing} onClick={() => onVerify(withDate({ keep_previous: true }))}>Matches, keep both (a separate test)</button>
          )}
          {hasHighlight && <button disabled={busy} onClick={() => setMode("edit")}>Edit <kbd>E</kbd></button>}
          <button disabled={busy} onClick={() => setMode("reject")}>Reject <kbd>R</kbd></button>
          <button disabled={busy} onClick={onSkip}>Skip <kbd>S</kbd></button>
        </div>
      )}
      {mode === "edit" && (
        <form className="edit" onSubmit={saveEdit} noValidate>
          <label>Value<input name="value" defaultValue={reportValue.value_raw} autoFocus /></label>
          <label>Unit<input name="unit" defaultValue={unit} /></label>
          {editError && <p className="error" role="alert">{editError}</p>}
          <button className="primary" type="submit" disabled={busy}>Save correction <kbd>Enter</kbd></button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </form>
      )}
      {mode === "reject" && (
        <fieldset className="reject">
          <legend>Why reject this value?</legend>
          {REJECT_REASONS.map(([r, label], i) => (
            <label key={r}>
              <input ref={i === 0 ? firstReason : undefined} type="radio" name="reason" value={r}
                     checked={reason === r} onChange={() => setReason(r)} /> {label}
            </label>
          ))}
          <button className="primary" disabled={!reason || busy} onClick={() => reason && onReject(reason)}>Reject</button>
          <button type="button" onClick={() => setMode("view")}>Cancel <kbd>Esc</kbd></button>
        </fieldset>
      )}
    </section>
  );
}
