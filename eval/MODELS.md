# Model comparison

The same pages read by each model, through the same grounding, gates and simulated caregiver (`python -m careledger.eval --models ...`). Only the model read differs. Sample: 10 known-layout, 6 new-layout and 8 real pages, 2026-12-19.

| Model | Pages | Silent errors | Wrong after review | Precision | Recall | F1 | Review rate | Auto-check share | Calls | Seconds per call | Failed calls |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini:gemini-3.5-flash-lite | 24 | 0 of 28 | 0 of 224 | 94 % | 95 % | 95 % | 89 % | 11 % | 31 | 4.9 s | 7 |

Silent errors: wrong auto-checked values (no person looked). Wrong after review: wrong values a caregiver verified, which the simulated caregiver never does, so a non-zero means a gate let a wrong value through as matching the page. Precision, recall and F1 are the model read alone, before any gate. Calls and seconds per call count only live calls that answered; failed calls are counted apart, retries included. NVIDIA NIM rows see each page as a JPEG under 180 KB (its inline image limit); the others see the PNG.

## Per slice (F1 · review rate)

| Model | Known layouts | New layouts | Real images |
|---|---|---|---|
| gemini:gemini-3.5-flash-lite | 100 % · 76 % | 85 % · 100 % | 97 % · 100 % |
