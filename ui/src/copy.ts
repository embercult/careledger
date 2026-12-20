/** Plain-language text for codes the API returns. One place, so the words stay consistent. */

export const REJECT_REASONS: Record<string, string> = {
  pii_not_checked: "This dataset image has not been checked for personal details yet, so it was not accepted.",
  qr_unreadable: "This file has no readable CareLedger test code, so it was not accepted. Only synthetic test reports and checked public dataset images are allowed.",
  qr_missing: "A page of this PDF has no CareLedger test code, so it was not accepted.",
  qr_bad_signature: "The test code on this file is not one CareLedger issued, so it was not accepted.",
  unsupported_type: "Only PDF, PNG and JPEG files can be uploaded.",
  unreadable_file: "This file could not be opened. It may be damaged.",
  too_many_pages: "This PDF has more than 50 pages.",
  page_too_large: "A page in this file is too large to process.",
  empty_file: "That file is empty.",
  too_large: "That file is larger than 20 MB.",
};

export const REPEATED_FILE = "Same file as earlier, not read again";

export function quotaWait(until: string): string {
  const at = new Date(until);
  const time = at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const day = at.toDateString() === new Date().toDateString() ? "" : ` on ${at.toLocaleDateString()}`;
  return `Waiting for model quota, resumes about ${time}${day}`;
}

export const DOC_STATUS: Record<string, string> = {
  received: "Waiting to be read",
  processing: "Being read",
  done: "Ready to review",
  refused: "Not accepted",
  dead: "Could not be read",
};

export const GROUNDING_REASONS: Record<string, string> = {
  missing_id: "the model pointed at words that are not on the page",
  label_mismatch: "the test name it pointed at does not match",
  value_mismatch: "the number it pointed at is different",
  value_is_range: "the number it pointed at is part of a range",
  unit_mismatch: "the unit differs from the page text",
  not_same_row: "the value is not on the same row as the test name",
};

export const PAGE_REASONS: Record<string, string> = {
  page_unreadable_by_model: "The model could not read this page.",
  no_rows_found: "No test results were found on this page.",
};

export const DISMISS_CODES: { code: string; label: string }[] = [
  { code: "page_not_a_lab_table", label: "Not a page of test results" },
  { code: "page_reviewed_manually", label: "I checked this page myself" },
  { code: "duplicate_page", label: "Duplicate page" },
  { code: "unreadable_scan", label: "Scan too poor to use" },
];

export function reasonText(code: string | null | undefined): string {
  return (code && REJECT_REASONS[code]) || "The file was not accepted.";
}

/** Why a value was not accepted automatically: one line per failing gate (design §7). */
export const GATE_TEXT: Record<string, string> = {
  approved_source: "the file is not from an approved source",
  grounded: "the value could not be confirmed on the page",
  unit_matches_evidence: "the model and the page text disagree on the unit",
  table_read_agrees: "the second, rule-based read of the table did not find the same value",
  exact_alias_loinc: "the test name is not one CareLedger knows exactly",
  unit_valid: "the unit is not in the unit table",
  value_plausible: "the value is outside plausible limits — possibly a misread",
  flag_consistent: "the printed high/low flag does not match the printed range",
  dates_valid: "the report dates are missing or implausible",
  layout_trusted: "this lab's layout is not yet trusted (3 fully checked reports needed)",
  patient_resolved: "the parent has not been chosen",
  grouping_certain: "it is not certain which report this page belongs to",
  text_layer_page: "the page is a photo or scan",
  pixels_agree: "a pixel read of the page did not match the page text",
};

export const ALWAYS_TEXT: Record<string, string> = {
  image_page: "values from photos are always checked by a person",
  regrouped: "this value was reopened, unlinked, or moved to another report or patient — check it again",
  abnormal: "the value is outside the printed range or flagged",
  censored_or_qualitative: "the result is a 'less than' or a word result",
  low_ocr_confidence: "the text reader was unsure of some characters",
};

/** Failing gates and always-review conditions in plain words ('grounded' has its own badge). */
export function whyReview(gates: Record<string, unknown>): string[] {
  const out: string[] = [];
  for (const [name, text] of Object.entries(GATE_TEXT)) {
    const g = gates[name] as { result?: string; detail?: string } | undefined;
    if (name === "grouping_certain" && g?.detail && g.result !== "pass") {
      out.push(g!.detail!);  // the specific reason: "changed from 6.1 in the report of …", "waiting for …"
    } else if (name !== "grounded" && g && g.result !== "pass") out.push(text);
  }
  const always = (gates["always_review"] ?? {}) as Record<string, boolean>;
  for (const [name, on] of Object.entries(always)) if (on && ALWAYS_TEXT[name]) out.push(ALWAYS_TEXT[name]!);
  return out;
}
