# Read A results (spike) — model gemini-3.8-flash

| Page | Complete JSON | finish_reason | Rows | Recall vs truth | Grounded | Value exact | Same row | Latency s | In tokens | Out tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| eka_002.png | True | STOP | 14 | n/a (hand-label) | 0.5714 | 1.0 | 0.5714 | 77.11 | 2419 | 1076 |
| eka_004.png | True | STOP | 1 | n/a (hand-label) | 1.0 | 1.0 | 1.0 | 73.61 | 2155 | 264 |
| eka_005.png | error | — | — | — | — | — | — | — | — | — |

Calls made: 6. Stopped on 429: False.

## Re-scored with page-tilt correction (no new Gemini calls)

The table above was scored before `estimate_skew` existed. eka_002 is a phone photo tilted ~1.4 deg at the
top and ~0 deg at the bottom (perspective / paper curl), so the right-hand columns sit up to ~70 px above
their label. Every cited value was the correct number (value exact 14/14); only the same-row check failed.

| Page | Estimated skew (dy/dx) | Grounded before | Grounded after |
|---|---|---|---|
| eka_002.png | -0.0144 | 0.5714 (8/14) | 0.8571 (12/14) |
| eka_004.png | 0.0168 | 1.0 (1/1) | 1.0 (1/1) |
| synth_basic / synth_dense | 0.0 | 1.0 | 1.0 (unchanged) |

Correction after the final review: the 2 rows still failing are the bottom two (RDW-cv, RDW-sd), which are nearly
level and *passed before* the correction. One page angle fixed the steep top rows and broke these level ones,
so one global tilt cannot fit a photo whose tilt varies down the page. They fail safe (go to review, never auto-accepted). Production direction: take
each OCR line's own angle (RapidOCR returns rotated polygons) or deskew/dewarp before OCR.

eka_005 was not read: 4 attempts all got 503 "high demand"; retry later.
