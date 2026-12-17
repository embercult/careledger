# Read A results (spike) — model gemini-3.5-flash-lite

| Page | Complete JSON | finish_reason | Rows | Recall vs truth | Grounded | Value exact | Same row | Latency s | In tokens | Out tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| synth_basic_p1.png | True | STOP | 12 | 12/12 | 1.0 | 1.0 | 1.0 | 6.65 | 2306 | 1952 |
| synth_dense_p1.png | True | STOP | 45 | 45/45 | 1.0 | 1.0 | 1.0 | 13.44 | 5051 | 6111 |
| eka_002.png | True | STOP | 14 | n/a (hand-label) | 0.8571 | 1.0 | 0.8571 | 12.39 | 2419 | 2364 |
| eka_004.png | True | STOP | 1 | n/a (hand-label) | 1.0 | 1.0 | 1.0 | 3.39 | 2155 | 406 |
| eka_005.png | True | STOP | 12 | n/a (hand-label) | 1.0 | 1.0 | 1.0 | 4.95 | 3531 | 1795 |

Calls made: 5. Stopped on 429: False.

## Flash-Lite vs 3.8 Flash on the same pages

Grounded columns above already include the page-tilt correction (`estimate_skew`).

- Synthetic: both models 12/12 and 45/45, recall and grounding 1.0. Lite 6.7 s / 13.4 s vs Flash 20-127 s / 61-122 s.
- eka_002 (photo): both 14 rows, 14/14 identical value text AND identical value word ids; 12/14 grounded for both.
  Differences: Lite appends the "Method: ..." line to the label (label check still passes); where RapidOCR
  misread a unit ("gm/md", "ff", "f"), Flash copied the OCR word as instructed and Lite wrote what the image
  shows ("gm/dl", "fl"). Unit text therefore needs its own check against the image, not just the OCR word.
- eka_004: identical single row from both (the range field swallows the printed interpretation note in both).
- eka_005: Flash got 503 four times; Lite read 12 rows, all grounded.
- Caveat: 5 pages, no hand labels for the real pages yet, so this shows agreement and grounding, not recall.
