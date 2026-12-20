import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useCallback, useState } from "react";
import { api, ApiError, type Schemas, unwrap } from "../api/client";
import { CheckCircleIcon } from "../icons";
import { type Change, type RejectReason, ValuePanel } from "../review/ValuePanel";
import { PageCrop } from "../review/PageCrop";
import { GroupingPanel } from "../review/GroupingPanel";
import { UnreadablePage } from "../review/UnreadablePage";
import { PatientPicker } from "../review/PatientPicker";
import "./review.css";

type Msg = { kind: "status" | "alert"; text: string } | null;

/** A correction outside the plausible range comes back as 422 asking for confirmation: its message, or "". */
function needsConfirm(err: unknown): string {
  const detail = err instanceof ApiError ? String((err.body as { detail?: unknown } | null)?.detail ?? "") : "";
  return detail.includes("confirm the correction") ? detail : "";
}

export function ReviewPage() {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<Msg>(null);
  const [skipped, setSkipped] = useState<number[]>([]);
  const [confirming, setConfirming] = useState<Change | null>(null);
  const next = useQuery({ queryKey: ["review", "next"], queryFn: async () => unwrap(await api.GET("/api/review/next")) });
  const patients = useQuery({ queryKey: ["patients"], queryFn: async () => unwrap(await api.GET("/api/patients")) });

  const act = useMutation({
    mutationFn: async (run: () => Promise<{ response: Response; data?: unknown; error?: unknown }>) => unwrap(await run()),
    onError: (err) => {
      const detail = needsConfirm(err);
      if (detail) {
        setMsg({ kind: "alert", text: `That looks implausible (${detail.split(":")[0]}). Check the page again.` });
        return;
      }
      setMsg({ kind: "alert", text: err instanceof ApiError && err.status === 409
        ? "Someone else changed this value — reloaded the latest."
        : (err instanceof ApiError && err.status === 422 && typeof (err.body as { detail?: unknown } | null)?.detail === "string"
          ? String((err.body as { detail: string }).detail)
          : "That did not save. Try again.") });
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["review", "next"] }),
  });

  const item = next.data;
  const reportValue = item?.report_value ?? null;

  const verify = useCallback((change?: Change) => {
    if (!reportValue) return;
    // confirm and keep_previous default to false on the server; send them only when set
    const body = { version: reportValue.version, ...(change ?? {}) } as Schemas["VerifyBody"];
    const corrected = Boolean(change?.value !== undefined || change?.unit !== undefined);
    setConfirming(null);
    act.mutate(() => api.POST("/api/values/{value_id}/verify", { params: { path: { value_id: reportValue.id } }, body }),
      { onError: (err) => { if (change && needsConfirm(err)) setConfirming(change); },
        onSuccess: () => setMsg({ kind: "status", text: `${corrected ? "Corrected" : "Verified"} · ${reportValue.label_text ?? reportValue.label_raw} ${change?.value ?? reportValue.value_raw} ${change?.unit ?? reportValue.unit_text ?? ""}` }) });
  }, [reportValue, act]);

  const reject = useCallback((reason: RejectReason) => {
    if (!reportValue) return;
    act.mutate(() => api.POST("/api/values/{value_id}/reject", { params: { path: { value_id: reportValue.id } }, body: { version: reportValue.version, reason } }),
      { onSuccess: () => setMsg({ kind: "status", text: `Rejected · ${reportValue.label_text ?? reportValue.label_raw}` }) });
  }, [reportValue, act]);

  const notOurs = useCallback(() => {
    if (!item?.report_id) return;
    act.mutate(() => api.POST("/api/reports/{report_id}/not-ours", { params: { path: { report_id: item.report_id! } } }),
      { onSuccess: () => setMsg({ kind: "status", text: "Not one of ours: its values were rejected." }) });
  }, [item, act]);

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
  const banner = msg && (
    <p role={msg.kind} className={`toast ${msg.kind}`}>
      {msg.text}
      {confirming && (
        <button disabled={act.isPending} onClick={() => verify({ ...confirming, confirm: true })}>
          Yes, the page says {confirming.value}
        </button>
      )}
    </p>
  );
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
        <div className="empty-card">
          <h1><CheckCircleIcon />Nothing to review</h1>
          <p className="muted">Every extracted value has been checked. See the timelines:</p>
          <ul className="patient-links">{(patients.data ?? []).map((p) => (
            <li key={p.id}><Link to="/patients/$patientId/timeline" params={{ patientId: String(p.id) }}>{p.display_name}</Link></li>
          ))}</ul>
        </div>
      </section>
    );
  }
  return (
    <section className="review">
      {banner}
      {skipped.includes(item.item_id) && <p className="muted">You skipped this one; it is the next in line again.</p>}
      {item.kind === "value" && reportValue && (
        <div className="review-grid">
          <PageCrop key={reportValue.id} imageUrl={reportValue.page_image_url} pageWidth={reportValue.page_width_px} pageHeight={reportValue.page_height_px}
                    bbox={reportValue.bbox ?? null} words={reportValue.row_words} citedIds={reportValue.cited_word_ids} />
          <ValuePanel key={`${reportValue.id}:${reportValue.version}`} reportValue={reportValue} busy={act.isPending} onVerify={verify} onReject={reject} onSkip={skip} />
        </div>
      )}
      {item.kind === "patient" && <PatientPicker patients={patients.data ?? []} page={item.page} busy={act.isPending} onPick={assign}
                                                 onNotOurs={notOurs} />}
      {((item.kind === "value" && !reportValue) || (item.kind === "unreadable_page" && !item.page)) && (
        <p role="alert" className="toast alert">This item in the review queue is incomplete; reload the page.</p>
      )}
      {item.kind === "grouping" && <GroupingPanel item={item} busy={act.isPending} onAnswer={answerGrouping} />}
      {item.kind === "unreadable_page" && item.page && <UnreadablePage item={item} busy={act.isPending} onDismiss={dismiss} />}
    </section>
  );
}
