import type { ValueView, ReviewItem } from "../api/client";

export function reportValue(over: Partial<ValueView> = {}): ValueView {
  return {
    id: "f1", report_id: "r1", page_id: 7, page_no: 1, page_image_url: "/api/pages/7/image",
    page_width_px: 2000, page_height_px: 2828, label_raw: "Haemoglobin", label_text: "Haemoglobin",
    value_raw: "12.4", unit_raw: "g/dL", unit_text: "g/dL", range_raw: "12.0 - 16.0", flag_raw: "",
    bbox: [200, 900, 1200, 960], cited_word_ids: ["w3", "w4"],
    row_words: [{ id: "w3", text: "Haemoglobin", box: [200, 900, 420, 960] }, { id: "w4", text: "12.4", box: [900, 905, 980, 955] },
                { id: "w5", text: "g/dL", box: [1100, 905, 1200, 955] }],
    gates: { grounded: { result: "pass", reasons: [] }, unit_matches_evidence: { result: "pass" } },
    status: "needs_review", version: 1, printed_times: 1, has_highlight: true,
    collection_date: "2026-02-15", needs_collection_date: false, ...over,
  };
}

export function valueItem(over: Partial<ValueView> = {}, reason = "step2_review_all"): ReviewItem {
  return { item_id: 1, kind: "value", reason, report_id: "r1", report_value: reportValue(over), page: null };
}
