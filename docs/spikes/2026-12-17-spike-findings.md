# Step 0 spike — findings

Date: 2026-12-17 · Branch `spike/step0` · Plan: [`2026-12-17-careledger-step0-spike.md`](../superpowers/plans/2026-12-17-careledger-step0-spike.md) · Design: rev 6 → **rev 7** (changes in §6)

The spike pushed 2 synthetic lab-report PDFs (12 and 45 rows) and real EkaCare lab-report images through
**words → Gemini read A → grounding**, to test the assumptions the design rests on before writing product code.
All code is throwaway (`spike/`); what survives is this document, decisions 036–041 and design rev 7.

Raw evidence: [`spike/out/`](../../spike/out/) — `install_log.md`, `ocr_bakeoff.md`, `ocr_bakeoff_with_paddle.md`,
`read_a_results_run1_synthetic.md`, `read_a_results_eka.md`, `read_a_results_lite.md`, `gemini_calls.jsonl`;
licences in [`licences.md`](licences.md).

## Summary

| # | Question | Answer | Decision |
|---|---|---|---|
| 1 | OCR engine; are real phone photos usable? | **RapidOCR.** Same accuracy as PaddleOCR, ~25× faster on CPU, clean install. Photos are usable: values read exactly on all 3 checked images (17/17 tokens). | 036 |
| 2 | Does Gemini cite valid word ids on a dense page? | **Yes.** 45/45 rows on the dense page, every cited value exact, every row on the right row, no truncation. On a real photo 14/14 values were exact; the *same-row check* was what failed, because of page tilt. | 037, 038 |
| 3 | Quota budget | 3.8 Flash at ~20 req/day would need **~12 days per full eval**. **Flash-Lite** (~500/day) matched it on all 5 pages: **~0.5 day per full eval**. Eval size stays. | 039 |
| 4 | Licences MIT-compatible? | **Yes.** Every dependency and OCR weight file is MIT/BSD/Apache-2.0; no AGPL installed. | (034 holds) |
| 5 | Enough EkaCare lab reports? | **Yes.** 218 lab reports (+70 prescriptions) of 288. 8 of the first 10 were usable → ~170 candidates for 30–50 labelled. | — |
| 6 | Design changes | Request timeout; tilt-aware same-row check; unit text checked against the cited word; 503 handling; slice C reported by capture type; Windows short venv path. | 040, 041; design rev 7 |

## 1. OCR engine, and whether real photos are usable

On 10 EkaCare lab-report images, CPU only (`ocr_bakeoff.md`, `ocr_bakeoff_with_paddle.md`):

| Engine | Seconds / image | Mean confidence | Install |
|---|---|---|---|
| RapidOCR 3.10 (PP-OCR models on ONNX Runtime) | 8–24 alone (18–41 beside Paddle) | 0.984–0.999 | `pip`, worked first time |
| PaddleOCR 3.8 PP-OCRv5 (3 images) | **350, 678, 442** | similar | crashed in oneDNN until `enable_mkldnn=False`; needed a short venv path (Windows MAX_PATH) |

Exact-token checks against the image (values, ranges, units, dates): eka_002 (phone photo) 6/6, eka_004 (digital) 5/5, eka_005 (digital) 6/6.

**What we saw in the data:** EkaCare mixes **digital renders** (eka_004, eka_005) and **phone photos of printouts** (eka_002,
tilted, uneven light). Both OCR well. Of the first 10 lab reports, eka_006 shows extra personal details (height, weight, marital
status) and was not sent to Gemini; eka_008 is a narrative histopathology report with no results table.

**Decision 036:** RapidOCR. Paddle gives no accuracy gain for a ~25× time cost and a fragile install.

## 2. Does Gemini cite the right word ids?

Read A sends the page image plus `[id] text` for every word; Gemini returns rows citing word ids, never coordinates.
Grounding then checks: cited ids exist, label text similar (≥ 0.8), value **exactly** equal after normalisation, and label/value/unit on the same row.

| Page | Model | Rows | Recall vs truth | Value exact | Same row | Grounded | Latency s | Tokens in / out |
|---|---|---|---|---|---|---|---|---|
| synth_basic (12 rows) | 3.8 Flash ×2 runs | 12 | 12/12 | 1.0 | 1.0 | 1.0 | 20, 127 | 2306 / 1063 |
| synth_dense (45 rows, 7.6 pt, 414 words) | 3.8 Flash ×2 runs | 45 | 45/45 | 1.0 | 1.0 | 1.0 | 61, 122 | 5051 / 4137 |
| eka_002 (photo) | 3.8 Flash | 14 | not hand-labelled | 1.0 | 0.57 → **0.86** | 0.57 → **0.86** | 77 | 2419 / 1076 |
| eka_004 (digital) | 3.8 Flash | 1 | not hand-labelled | 1.0 | 1.0 | 1.0 | 74 | 2155 / 264 |
| eka_005 (digital) | 3.8 Flash | — | 503 on all 4 tries | | | | | |
| all 5 pages | **3.5 Flash-Lite** | same | same | 1.0 | same | same | **3–13** | +50–90% output tokens |

"→" is after the page-tilt correction (decision 038). No `MAX_TOKENS` truncation on any page; JSON always complete. Run-to-run: the two 3.8 Flash runs on synthetic pages gave identical rows.

**The real-photo finding.** On eka_002 every cited value was the correct word, but 6 of 14 rows failed the same-row check. The photo
is tilted about 1.4°: 2,550 px to the right of a label, the unit column sits about 70 px higher, about half a row. The fix, written test first: estimate the page's tilt as
the median label-to-far-column slope, capped at ±2°, and compare rows along that slope. The cap matters: a value cited from the *next*
row (~150 px away) still fails. 12/14 now pass. The 2 rows still failing are at the top of the photo, where the tilt is steepest; the
tilt varies down the page (perspective or paper curl), which one angle can't fit. They fail in the safe direction, into review.

**Flash vs Flash-Lite on the same photo:** same 14 values and **the same cited word ids** for every row. Two differences:
Lite appends the "Method: …" line to labels (the label check still passes). And where RapidOCR misread a unit ("gm/md", "ff"), 3.8 Flash copied
the OCR word as told, while Lite wrote what the image shows ("gm/dl", "fl"). So **unit text can't be trusted just because a word id was cited**:
it has to be checked against the cited word's own text, and a mismatch sends the row to review.

**Decision 037:** word-id provenance works, including on a 45-row page; no table-region splitting needed at this density.

## 3. Quota budget

**Limits.** The spike did not get official numbers; AI Studio shows them per account at <https://aistudio.google.com/rate-limit>.
Third-party reports for the free tier: **gemini-3.8-flash ≈ 5 RPM, 250k TPM, 20 RPD**; **gemini-3.5-flash-lite ≈ 15 RPM, 250k TPM, 500 RPD**.
*Unverified: the author should confirm in AI Studio; the conclusion holds unless Lite's daily limit is under ~200.*

**Measured per page** (mean of 5 pages): input ≈ 3.1k tokens; output ≈ 1.3k (Flash) / 2.5k (Lite). One read A call per page, plus
one bounded retry when any row fails grounding. Retry rate seen: 0 of 4 synthetic page-runs, 1 of 3 real pages, so planned at **10%
for synthetic, 100% for photos** (worst case). 503s: 4 of 10 logged 3.8 Flash calls failed on "high demand" (0 of 5 on Lite; one earlier crash predates error logging); whether those count against the daily
limit is unknown, so +20% is added.

| Slice | Pages | Calls / page | Calls |
|---|---|---|---|
| A synthetic, development layouts | ~60 | 1.1 | 66 |
| B synthetic, held-out layouts | ~30 | 1.1 | 33 |
| C real EkaCare (≤ 50) | 50 | 2.0 | 100 |
| 503 overhead | | +20% | 40 |
| **One full uncached eval** | **140** | | **~240** |

| Model | Days of free quota per full eval | Wall-clock at the RPM limit | TPM check |
|---|---|---|---|
| gemini-3.8-flash (20 RPD) | **~12 days** | 48 min/day | fine |
| gemini-3.5-flash-lite (500 RPD) | **~0.5 day** | ~16 min | 15 RPM × ~5.6k ≈ 84k < 250k: fine |

Expected runs: the eval uses the page cache, so a full uncached run happens about 3 times (first run, after the "parser frozen" tag,
and the run-to-run variance check). Development runs re-read only pages whose prompt, schema or model changed.

**Conclusion: one full eval = ~0.5 day of free quota on Flash-Lite, ~12 days on 3.8 Flash.** The design rule ("more than ~1 day → shrink the eval")
is met with Flash-Lite, so **the eval keeps its planned size**. 3.8 Flash runs on a fixed **20-page comparison sample** (one day's quota), reported
next to Lite, so a model gap would show up.

**Decision 039:** Flash-Lite is read A's model; 3.8 Flash on a 20-page sample for comparison.

## 4. Licences

All runtime dependencies and the OCR weights (PP-OCRv5 via RapidOCR, Apache-2.0) are permissive ([`licences.md`](licences.md)). The repo stays
**MIT**; PyMuPDF (AGPL) is not installed. If OCR weights are ever bundled into an image, include their Apache-2.0 NOTICE.

## 5. EkaCare lab-report count

`ekacare/medical_records_parsing_validation_set` (MIT, gated; click-through accepted by the author): **288 records: 218 lab reports,
70 prescriptions** (`eka_type_counts.json`). 8 of the first 10 lab reports were usable (one narrative pathology report, one with extra personal
details). That suggests ~170 candidates, plenty for 30–50 labelled. The sample is a mix of digital renders and phone photos, so slice C is
**reported by capture type** (decision 041).

## 6. Design changes (rev 7)

| Change | Why (evidence) | Where in design |
|---|---|---|
| **Every Gemini call has a 180 s request timeout**; a timeout is retried like a 503, then rescheduled. | A call with no timeout hung the spike run for 8 hours. | §5.1 Gemini client; §8 |
| **Same-row check corrects for page tilt** (median slope, ±2° cap) for images; production should use each OCR line's own angle (RapidOCR returns rotated boxes) or deskew before OCR. | Photo tilted 1.4°: 6/14 correct rows failed. | §7; §8 |
| **Unit (and label) text comes from the cited words**, not the model's string; a mismatch routes to review. | Lite "corrected" OCR unit misreads from the image; Flash copied them. | §7 |
| **503 "high demand" is normal on the free tier**; the client spaces retries 30 / 90 / 180 s, then reschedules through `run_after`. It never silently switches model (that would change eval results). | 4 of 10 logged 3.8 Flash calls returned 503; one page failed all 4 tries. Lite: 0 of 5. | §5.1; §8 |
| **Read A model: Flash-Lite**; 3.8 Flash on a 20-page comparison sample. | Quota table; same word ids on all 5 pages; 5–10× faster. | §5.1; §9; §12 |
| **OCR: RapidOCR.** | Bake-off. | §5.1 |
| **Slice C reported by capture type** (digital vs photo). | The dataset mixes both, and they behave differently in grounding. | §9 |
| **Windows dev: virtualenv at a short path.** | PaddleOCR and its dependencies hit MAX_PATH from a deep path; Docker is unaffected. | README |

Not changed: grounding by OCR word ids (037), images never auto-accept (017), the eval design (023), the licence (034).

## Issues found during the spike (for the video's "self-awareness" beat)

1. **The watermark leaked into values.** The diagonal "SYNTHETIC" watermark merged into a value ("Y0.21"): pdfminer's `upright` flag misses 30° text. Fixed by filtering characters on the text matrix.
2. **The dense report spilled to 2 pages.** Fixed with a 7.6 pt stylesheet (1 page, 414 words).
3. **PaddleOCR failed to install and run.** It hit Windows MAX_PATH, then crashed in oneDNN; even after both were worked around it took 5–11 min per image, and lost the bake-off.
4. **Gemini 503s crashed the first run.** Fixed with retries and backoff, test first.
5. **No request timeout.** One call hung a run for 8 hours. Fixed with a 180 s timeout, test first.
6. **The same-row check failed on tilted photos.** The model was right and our check was wrong. Fixed with tilt correction, test first; the remaining gap is documented.
7. **A tool overwrote a hand-edited file.** Re-running the licence script overwrote the hand-written conclusion in `licences.md`; restored from git.
