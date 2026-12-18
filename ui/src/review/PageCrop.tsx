import { useCallback, useEffect, useRef, useState } from "react";
import type { Schemas } from "../api/client";

interface Props {
  imageUrl: string;
  pageWidth: number;
  pageHeight: number;
  bbox: number[] | null;
  words: Schemas["RowWord"][];
  citedIds: string[];
}

/** The original page with the reportValue's row outlined and the cited words filled. The SVG overlay works in page
 *  pixels (viewBox) so the highlight stays on the words at whatever size the image is displayed. */
export function PageCrop({ imageUrl, pageWidth, pageHeight, bbox, words, citedIds }: Props) {
  const frame = useRef<HTMLDivElement>(null);
  const page = useRef<HTMLDivElement>(null);
  const [whole, setWhole] = useState(false);
  const cited = new Set(citedIds);

  // Centre the outlined row in the frame. The page box has the page's shape before the image loads
  // (aspect-ratio), and this runs again on load, so the row is in view even on a first, uncached page.
  const centre = useCallback(() => {
    const f = frame.current, p = page.current;
    if (!f || !p || !bbox || whole || p.clientWidth === 0) return;
    const scale = p.clientWidth / pageWidth;
    f.scrollTop = Math.max(0, ((bbox[1]! + bbox[3]!) / 2) * scale - f.clientHeight / 2);
  }, [bbox, pageWidth, whole]);
  useEffect(centre, [centre, imageUrl]);

  return (
    <figure className="crop">
      <div ref={frame} className={whole ? "crop-frame whole" : "crop-frame"}>
        <div ref={page} className="crop-page" style={{ aspectRatio: `${pageWidth} / ${pageHeight}` }}>
          <img src={imageUrl} alt="Original report page" draggable={false} width={pageWidth} height={pageHeight}
               onLoad={centre} />
          <svg viewBox={`0 0 ${pageWidth} ${pageHeight}`} preserveAspectRatio="none" aria-hidden="true">
            {words.filter((w) => !cited.has(w.id)).map((w) => (
              <rect key={w.id} className="word" x={w.box[0]} y={w.box[1]} width={w.box[2]! - w.box[0]!}
                    height={w.box[3]! - w.box[1]!} />
            ))}
            {words.filter((w) => cited.has(w.id)).map((w) => (
              <rect key={w.id} className="cited" x={w.box[0]} y={w.box[1]} width={w.box[2]! - w.box[0]!}
                    height={w.box[3]! - w.box[1]!} />
            ))}
            {bbox && (
              <rect className="crop" x={bbox[0]} y={bbox[1]} width={bbox[2]! - bbox[0]!} height={bbox[3]! - bbox[1]!} />
            )}
          </svg>
        </div>
      </div>
      <figcaption>
        <button type="button" className="link" onClick={() => setWhole((v) => !v)}>
          {whole ? "Back to the highlighted row" : "Show whole page"}
        </button>
      </figcaption>
    </figure>
  );
}
