import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { type ChangeEvent, type DragEvent, useState } from "react";
import { api, type DocumentRow, unwrap } from "../api/client";
import { DOC_STATUS, quotaWait, REPEATED_FILE, reasonText } from "../copy";
import { UploadIcon } from "../icons";
import "./inbox.css";

export const inboxConfig = { pollMs: 3000 };
const BUSY = new Set(["received", "processing"]);

type Notice = { kind: "ok" | "error"; text: string } | null;

export function InboxPage() {
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<Notice>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const docs = useQuery({
    queryKey: ["documents"],
    queryFn: async () => unwrap(await api.GET("/api/documents")),
    // a repeated file is never read again, so it is not busy whatever its status says
    refetchInterval: (q) => ((q.state.data ?? []).some((d) => !d.repeat_of && BUSY.has(d.status))
      ? inboxConfig.pollMs : false),
  });

  async function upload(file: File) {
    setUploading(true);
    setNotice(null);
    const form = new FormData();
    form.append("file", file);
    const res = await api.POST("/api/documents", {
      body: { file: file.name },
      bodySerializer: () => form,
    });
    setUploading(false);
    const body = (res.data ?? res.error) as { status?: string; reason?: string | null; repeat_of?: string | null };
    if (res.response.ok) {
      setNotice({ kind: "ok", text: body.repeat_of
        ? `${file.name} was already uploaded; linked to the earlier copy.`
        : `Uploaded ${file.name}. It will be read in a moment.` });
    } else {
      setNotice({ kind: "error", text: reasonText(body?.reason) });
    }
    await queryClient.invalidateQueries({ queryKey: ["documents"] });
  }

  function onPick(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (f) void upload(f);
    e.target.value = "";
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f) void upload(f);
  }

  const ready = (docs.data ?? []).some((d) => d.status === "done");
  return (
    <section className="inbox">
      <div className="page-head">
        <h1>Inbox</h1>
        {ready && <Link className="cta-link" to="/review">Review extracted values →</Link>}
      </div>
      <label
        className={dragging ? "drop dragging" : "drop"}
        onDragEnter={(e) => { e.preventDefault(); setDragging(true); }}
        onDragOver={(e) => e.preventDefault()}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <span className="drop-icon"><UploadIcon /></span>
        <span className="drop-title">{uploading ? "Uploading…" : "Drop a report here, or choose a report (PDF, PNG, JPEG)"}</span>
        <span className="drop-hint muted">PDFs, scans, and photos up to 20 MB · checked by source guard at intake</span>
        <input type="file" accept="application/pdf,image/png,image/jpeg" onChange={onPick} disabled={uploading}
               aria-label="Choose a report" />
      </label>
      {notice && <p role={notice.kind === "error" ? "alert" : "status"} className={`notice ${notice.kind}`}>{notice.text}</p>}
      <DocumentTable rows={docs.data ?? []} loading={docs.isLoading} />
    </section>
  );
}

function DocumentTable({ rows, loading }: { rows: DocumentRow[]; loading: boolean }) {
  if (loading) return <p className="muted">Loading…</p>;
  if (rows.length === 0) return <p className="muted">No reports yet.</p>;
  return (
    <div className="table-card">
      <table className="docs">
        <thead><tr><th>Received</th><th>Source</th><th>Status</th><th>From</th><th /></tr></thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.id} className={`status-${d.status}`}>
              <td className="mono-date">{new Date(d.received_at).toLocaleString()}</td>
              <td><span className="source-chip">{d.source === "public_dataset" ? "public dataset" : d.source}</span></td>
              <td>
                <span className={`status-pill pill-${d.repeat_of ? "repeated" : d.status}`}>
                  {d.repeat_of ? REPEATED_FILE : (DOC_STATUS[d.status] ?? d.status)}
                </span>
                {d.waiting_until && <span className="muted"> · {quotaWait(d.waiting_until)}</span>}
                {d.reports_note && <span className="muted"> · {d.reports_note}</span>}
                {d.reject_reason && <span className="muted"> · {reasonText(d.reject_reason)}</span>}
              </td>
              <td>{d.channel === "whatsapp" ? `WhatsApp · ${d.sent_by ?? "a family phone"}` : (d.uploaded_by ?? "—")}</td>
              <td>{d.status !== "refused" && (
                <Link className="trace-link" to="/documents/$documentId/trace" params={{ documentId: d.id }}>Trace</Link>
              )}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
