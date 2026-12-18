import { useMemo } from "react";
import type { Patient, Schemas } from "../api/client";
import { PageCrop } from "./PageCrop";
import { useShortcuts } from "./useShortcuts";

interface Props {
  patients: Patient[];
  page: Schemas["PageRef"] | null | undefined;
  busy: boolean;
  onPick: (id: number) => void;
  onNotOurs: () => void;
}

export function PatientPicker({ patients, page, busy, onPick, onNotOurs }: Props) {
  const keys = useMemo(() => Object.fromEntries(patients.slice(0, 9).map((p, i) => [String(i + 1), () => onPick(p.id)])),
    [patients, onPick]);
  useShortcuts(keys, !busy);
  const panel = (
    <section className="value-panel">
      <h2>Whose report is this?</h2>
      <p className="muted">Check the name on the report, then choose the parent it belongs to.</p>
      <div className="actions">
        {patients.map((p, i) => (
          <button key={p.id} disabled={busy} onClick={() => onPick(p.id)}>{p.display_name} <kbd>{i + 1}</kbd></button>
        ))}
        <button disabled={busy} onClick={onNotOurs}>Not one of ours</button>
      </div>
    </section>
  );
  if (!page) return panel;
  return (
    <div className="review-grid">
      <PageCrop imageUrl={page.page_image_url} pageWidth={page.page_width_px} pageHeight={page.page_height_px}
                bbox={[0, 0, page.page_width_px, Math.round(page.page_height_px * 0.2)]} words={[]} citedIds={[]} />
      {panel}
    </div>
  );
}
