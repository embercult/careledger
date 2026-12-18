import { useMemo } from "react";
import type { Schemas } from "../api/client";
import { PageCrop } from "./PageCrop";
import { useShortcuts } from "./useShortcuts";

/** "Same report?" — two files share a lab, collection date and parent but no test. Y joins them, N keeps them
 *  apart. There is no default: Enter does nothing, because merging moves values between reports. */
export function GroupingPanel({ item, busy, onAnswer }: {
  item: Schemas["ReviewItem"]; busy: boolean; onAnswer: (same: boolean) => void;
}) {
  useShortcuts(useMemo(() => ({ y: () => onAnswer(true), n: () => onAnswer(false) }), [onAnswer]), !busy);
  const crop = (p: Schemas["PageRef"] | null | undefined, label: string) => p && (
    <figure className="grouping-page">
      <figcaption className="muted">{label}</figcaption>
      <PageCrop imageUrl={p.page_image_url} pageWidth={p.page_width_px} pageHeight={p.page_height_px}
                bbox={null} words={[]} citedIds={[]} />
    </figure>
  );
  return (
    <div className="review-grid">
      <div className="grouping-pages">
        {crop(item.other_page, "Received earlier")}
        {crop(item.page, "Just received")}
      </div>
      <section className="reportValue-panel">
        <h2>Same report?</h2>
        <p className="muted">Both are from the same lab, collected the same day, for the same parent, with no test in
          common — like one report sent as two photos. If they are one report, their values will be shown together;
          anything already checked is checked again.</p>
        <div className="actions">
          <button disabled={busy} onClick={() => onAnswer(true)}>Yes, one report <kbd>Y</kbd></button>
          <button disabled={busy} onClick={() => onAnswer(false)}>No, two reports <kbd>N</kbd></button>
        </div>
      </section>
    </div>
  );
}
