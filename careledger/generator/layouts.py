"""Fictional report layouts. Step 1 has two; the rest (and the held-out ones) come in step 4."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    name: str
    rows_per_page: int
    extra_css: str = ""


BASE_CSS = """
@page { size: A4; margin: 0; }
html, body { margin: 0; padding: 0; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 9.5pt; color: #111; }
.page { position: relative; width: 210mm; height: 297mm; box-sizing: border-box; padding: 12mm;
        page-break-after: always; overflow: hidden; }
.page:last-child { page-break-after: auto; }
.wm { position: absolute; top: 40%; left: 5%; font-size: 90pt; color: rgba(200,0,0,0.10);
      transform: rotate(-30deg); z-index: 0; font-weight: bold; }
h1 { font-size: 14pt; margin: 0; } .sub { font-size: 8pt; color: #555; }
table.hdr td { padding: 1px 10px 1px 0; }
table.res { width: 100%; border-collapse: collapse; margin-top: 6px; position: relative; z-index: 1;
            table-layout: fixed; }  /* real lab templates have fixed columns; layout fingerprints rely on it */
table.res col.c-test { width: 46%; } table.res col.c-result { width: 14%; } table.res col.c-unit { width: 15%; }
table.res col.c-range { width: 25%; }
table.res th { text-align: left; border-bottom: 1.5px solid #000; padding: 3px 4px; }
table.res td { padding: 3px 4px; border-bottom: 0.5px solid #ddd; }
b.flag { margin-left: 4px; }
.qr { position: absolute; right: 12mm; bottom: 12mm; width: 24mm; height: 24mm; }
.foot { position: absolute; left: 12mm; bottom: 12mm; font-size: 7pt; color: #555; }
"""

LAYOUTS = {
    "basic": Layout("basic", rows_per_page=12),
    # Dense panels in India pack many rows on one page with small type.
    "dense": Layout("dense", rows_per_page=40, extra_css="body { font-size: 7.6pt; } table.res td { padding: 0.5px 4px; }"),
    # Held-out layouts (slice B), written from independent descriptions after the parser was frozen; one page each.
    "heldout_1": Layout("heldout_1", rows_per_page=40),
    "heldout_2": Layout("heldout_2", rows_per_page=40),
    "heldout_3": Layout("heldout_3", rows_per_page=40),
}
DEV_LAYOUTS = ("basic", "dense")
HELDOUT_LAYOUTS = ("heldout_1", "heldout_2", "heldout_3")
