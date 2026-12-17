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

export const DOC_STATUS: Record<string, string> = {
  received: "Waiting to be read",
  processing: "Being read",
  done: "Ready to review",
  rejected: "Not accepted",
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
