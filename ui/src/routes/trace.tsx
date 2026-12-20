import { useQuery } from "@tanstack/react-query";
import { api, type Schemas, unwrap } from "../api/client";
import { ALWAYS_TEXT, GATE_TEXT } from "../copy";
import { traceRoute } from "../router";
import "./trace.css";

const GATE_ORDER = Object.keys(GATE_TEXT);
const STATUS_TEXT: Record<string, string> = {
  auto_checked: "auto-checked, not yet reviewed", needs_review: "waiting for review", verified: "checked by a family member",
  rejected: "rejected", replaced: "replaced by a correction", extracted: "extracted",
};

type Gate = { result?: string; detail?: string };

export function TracePage() {
  const { documentId } = traceRoute.useParams();
  const trace = useQuery({
    queryKey: ["trace", documentId],
    queryFn: async () => unwrap(await api.GET("/api/documents/{document_id}/trace", { params: { path: { document_id: documentId } } })),
  });
  if (trace.isLoading) return <p className="muted">Loading…</p>;
  if (!trace.data) return <p role="alert" className="error">Could not load this document's trace.</p>;
  const t = trace.data;
  return (
    <section className="trace">
      <h1>Document trace</h1>
      <p className="trace-meta">Received {new Date(t.document.received_at ?? "").toLocaleString()} · {t.document.source} · {t.document.status}</p>

      <h2>Pipeline steps</h2>
      <div className="table-card">
        <table aria-label="Pipeline steps">
          <thead><tr><th>Step</th><th>Status</th><th>Attempts</th><th>What happened</th></tr></thead>
          <tbody>{t.steps.map((s) => (
            <tr key={s.step}>
              <td className="mono">{s.step}</td><td>{s.status}</td>
              <td>{s.attempts}{s.deferrals ? ` (+${s.deferrals} quota waits)` : ""}</td>
              <td>{s.output}<ul>{s.attempts_detail.filter((a) => a.error).map((a) => (
                <li key={a.attempt}>attempt {a.attempt}: {a.error}</li>
              ))}</ul></td>
            </tr>
          ))}</tbody>
        </table>
      </div>

      <h2>Model calls</h2>
      {t.llm_calls.length === 0 ? <p className="muted">None (cached or not needed).</p> : (
        <div className="table-card">
          <table aria-label="Model calls">
            <thead><tr><th>Page</th><th>Model</th><th>Result</th><th>Time</th><th>Tokens in/out</th></tr></thead>
            <tbody>{t.llm_calls.map((c, i) => (
              <tr key={i}><td>{c.page_no}</td><td className="mono">{c.model}</td><td>{c.cache_hit ? "cache" : c.outcome}{c.error ? ` — ${c.error}` : ""}</td>
                <td className="mono">{c.latency_s != null ? `${c.latency_s} s` : "—"}</td><td className="mono">{c.input_tokens ?? "—"} / {c.output_tokens ?? "—"}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}

      <h2>Gates per value</h2>
      <div className="table-card gates-wrap">
        <table aria-label="Gates per value" className="gates">
          <thead><tr><th>Value</th><th>Status</th>{GATE_ORDER.map((g) => <th key={g} title={GATE_TEXT[g]}>{g.replace(/_/g, " ")}</th>)}<th>Review reasons</th></tr></thead>
          <tbody>{t.report_values.map((f: Schemas["TraceValue"]) => {
            const always = Object.entries((f.gates["always_review"] ?? {}) as Record<string, boolean>).filter(([, on]) => on);
            return (
              <tr key={f.id}>
                <td><strong>{f.label}</strong> {f.value} {f.unit}</td>
                <td>{STATUS_TEXT[f.status] ?? f.status}</td>
                {GATE_ORDER.map((g) => {
                  const gate = (f.gates[g] ?? {}) as Gate;
                  return <td key={g} className={`gate ${gate.result ?? "none"}`} title={gate.detail || GATE_TEXT[g]}>{gate.result ?? "—"}</td>;
                })}
                <td>{always.map(([k]) => ALWAYS_TEXT[k] ? k.replace(/_/g, " ") : k).join(", ") || "—"}</td>
              </tr>
            );
          })}</tbody>
        </table>
      </div>
    </section>
  );
}
