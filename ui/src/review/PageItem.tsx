import { useState } from "react";
import type { Schemas } from "../api/client";
import { DISMISS_CODES, PAGE_REASONS } from "../copy";
import { PageCrop } from "./PageCrop";

export function PageItem({ item, busy, onDismiss }: { item: Schemas["ReviewItem"]; busy: boolean; onDismiss: (code: string) => void }) {
  const [code, setCode] = useState<string | null>(null);
  const page = item.page!;
  return (
    <div className="review-grid">
      <PageCrop imageUrl={page.page_image_url} pageWidth={page.page_width_px} pageHeight={page.page_height_px}
                bbox={null} words={[]} citedIds={[]} />
      <section className="reportValue-panel">
        <h2>{PAGE_REASONS[item.reason] ?? "This page needs a look."}</h2>
        <p className="muted">Look at the page. If it has results you need, note them; then close this item.</p>
        <fieldset className="reject">
          {DISMISS_CODES.map((d) => (
            <label key={d.code}><input type="radio" name="dismiss" onChange={() => setCode(d.code)} /> {d.label}</label>
          ))}
        </fieldset>
        <button className="primary" disabled={!code || busy} onClick={() => code && onDismiss(code)}>Close this item</button>
      </section>
    </div>
  );
}
