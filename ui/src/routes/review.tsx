import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useCallback, useState } from "react";
import { api, ApiError, unwrap } from "../api/client";
import { type Change, FactPanel } from "../review/FactPanel";
import { PageCrop } from "../review/PageCrop";
import { GroupingPanel } from "../review/GroupingPanel";
import { PageItem } from "../review/PageItem";
import { PatientPicker } from "../review/PatientPicker";
import "./review.css";

type Msg = { kind: "status" | "alert"; text: string } | null;

export function ReviewPage() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<Msg>(null);
  const [skipped, setSkipped] = useState<number[]>([]);
  const next = useQuery({ queryKey: ["review", "next"], queryFn: async () => unwrap(await api.GET("/api/review/next")) });
  const patients = useQuery({ queryKey: ["patients"], queryFn: async () => unwrap(await api.GET("/api/patients")) });

  const act = useMutation({
    mutationFn: async (run: () => Promise<{ response: Response; data?: unknown; error?: unknown }>) => unwrap(await run()),
    onError: (err) => {
      setMsg({ kind: "alert", text: err instanceof ApiError && err.status === 409
        ? "Someone else changed this value — reloaded the latest."
        : "That did not save. Try again." });
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["review", "next"] }),
  });

  const item = next.data;
  const fact = item?.fact ?? null;

  const verify = useCallback((change?: Change) => {
    if (!fact) return;
    const body = { version: fact.version, ...(change ?? {}) };
    act.mutate(() => api.POST("/api/facts/{fact_id}/verify", { params: { path: { fact_id: fact.id } }, body }),
      { onSuccess: () => setMsg({ kind: "status", text: `${change ? "Corrected" : "Verified"} · ${fact.label_text ?? fact.label_raw} ${change?.value ?? fact.value_raw} ${change?.unit ?? fact.unit_text ?? ""}` }) });
  }, [fact, act]);

  const reject = useCallback((reason: string) => {
    if (!fact) return;
    act.mutate(() => api.POST("/api/facts/{fact_id}/reject", { params: { path: { fact_id: fact.id } }, body: { version: fact.version, reason } }),
      { onSuccess: () => setMsg({ kind: "status", text: `Rejected · ${fact.label_text ?? fact.label_raw}` }) });
  }, [fact, act]);

  const assign = useCallback((patientId: number) => {
    if (!item?.report_id) return;
    act.mutate(() => api.POST("/api/reports/{report_id}/patient", { params: { path: { report_id: item.report_id! } }, body: { patient_id: patientId } }),
      { onSuccess: () => setMsg({ kind: "status", text: "Report assigned." }) });
  }, [item, act]);

  const dismiss = useCallback((code: string) => {
    if (!item) return;
    act.mutate(() => api.POST("/api/review/{item_id}/dismiss", { params: { path: { item_id: item.item_id } }, body: { reason: code } }),
      { onSuccess: () => setMsg({ kind: "status", text: "Page item closed." }) });
  }, [item, act]);

  const answerGrouping = useCallback((same: boolean) => {
    if (!item) return;
    act.mutate(() => api.POST("/api/review/{item_id}/grouping", { params: { path: { item_id: item.item_id } }, body: { same } }),
      { onSuccess: () => setMsg({ kind: "status", text: same ? "Joined into one report." : "Kept as two reports." }) });
  }, [item, act]);

  const skip = useCallback(() => {
    if (item) setSkipped((s) => [...s, item.item_id]);
    setMsg({ kind: "status", text: "Skipped for now; it stays in the queue." });
  }, [item]);

  if (next.isLoading) return <p className="muted">Loading…</p>;
  const banner = msg && <p role={msg.kind} className={`toast ${msg.kind}`}>{msg.text}</p>;
  if (next.isError) {
    return (
      <section>
        <p role="alert" className="toast alert">Could not load the review queue. Nothing has been skipped.</p>
        <button onClick={() => void next.refetch()}>Try again</button>
      </section>
    );
  }
  if (!item) {
    return (
      <section>
        {banner}
        <h1>Nothing to review</h1>
        <p className="muted">Every extracted value has been checked. See the timelines:</p>
        <ul>{(patients.data ?? []).map((p) => (
          <li key={p.id}><Link to="/patients/$patientId/timeline" params={{ patientId: String(p.id) }}>{p.display_name}</Link></li>
        ))}</ul>
      </section>
    );
  }
  return (
    <section className="review">
      {banner}
      {skipped.includes(item.item_id) && <p className="muted">You skipped this one; it is the next in line again.</p>}
      {item.kind === "fact" && fact && (
        <div className="review-grid">
          <PageCrop key={fact.id} imageUrl={fact.page_image_url} pageWidth={fact.page_width_px} pageHeight={fact.page_height_px}
                    bbox={fact.bbox ?? null} words={fact.row_words} citedIds={fact.cited_word_ids} />
          <FactPanel key={`${fact.id}:${fact.version}`} fact={fact} busy={act.isPending} onVerify={verify} onReject={reject} onSkip={skip} />
        </div>
      )}
      {item.kind === "patient" && <PatientPicker patients={patients.data ?? []} page={item.page} busy={act.isPending} onPick={assign} />}
      {((item.kind === "fact" && !fact) || (item.kind === "page" && !item.page)) && (
        <p role="alert" className="toast alert">This review item is incomplete; reload the page.</p>
      )}
      {item.kind === "grouping" && <GroupingPanel item={item} busy={act.isPending} onAnswer={answerGrouping} />}
      {item.kind === "page" && item.page && <PageItem item={item} busy={act.isPending} onDismiss={dismiss} />}
    </section>
  );
}
