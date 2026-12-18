import { screen, within } from "@testing-library/react";
import { mockServer } from "../test/server";
import { ME, renderApp } from "../test/render";

const TRACE = {
  document: { id: "d1", status: "done", source: "synthetic", received_at: "2026-12-17T10:00:00+00:00" },
  steps: [
    { step: "pages", status: "done", attempts: 1, deferrals: 0, last_error: null, output: "1 pages",
      attempts_detail: [{ attempt: 1, started_at: "t", ended_at: "t", outcome: "ok", error: null, worker: "w" }] },
    { step: "extract", status: "done", attempts: 2, deferrals: 1, last_error: null, output: "8 values, 8 grounded",
      attempts_detail: [{ attempt: 1, started_at: "t", ended_at: "t", outcome: "error", error: "TimedOut('no answer')", worker: "w" },
                        { attempt: 2, started_at: "t", ended_at: "t", outcome: "ok", error: null, worker: "w" }] },
  ],
  llm_calls: [{ page_no: 1, model: "gemini-3.5-flash-lite", cache_hit: false, latency_s: 9.8, input_tokens: 3000,
                output_tokens: 1200, outcome: "ok", error: null, ts: "t" }],
  report_values: [
    { id: "f1", label: "Urea", value: "32", unit: "mg/dL", status: "auto_checked",
      gates: { grounded: { result: "pass" }, table_read_agrees: { result: "pass" }, layout_trusted: { result: "pass" },
               always_review: { abnormal: false } } },
    { id: "f2", label: "HbA1c", value: "7.8", unit: "%", status: "needs_review",
      gates: { grounded: { result: "pass" }, table_read_agrees: { result: "fail", detail: "value differs: table read '7.9'" },
               layout_trusted: { result: "pass" }, always_review: { abnormal: true } } },
  ],
};

test("trace shows steps, retries, model calls and gates per reportValue", async () => {
  const server = mockServer();
  server.on("GET /api/me", ME);
  server.on("GET /api/patients", []);
  server.on("GET /api/documents/d1/trace", TRACE);
  renderApp("/documents/d1/trace");
  expect(await screen.findByText(/TimedOut\('no answer'\)/)).toBeInTheDocument();
  expect(screen.getByText(/gemini-3\.5-flash-lite/)).toBeInTheDocument();
  const gates = screen.getByRole("table", { name: "Gates per value" });
  const hba1c = within(gates).getByRole("row", { name: /HbA1c/ });
  expect(within(hba1c).getByText("fail")).toHaveAttribute("title", "value differs: table read '7.9'");
  expect(within(hba1c).getByText(/abnormal/)).toBeInTheDocument();
  expect(within(within(gates).getByRole("row", { name: /Urea/ })).getByText(/auto-checked/)).toBeInTheDocument();
});
