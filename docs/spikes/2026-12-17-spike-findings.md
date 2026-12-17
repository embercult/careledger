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
| 1 | OCR engine; are real phone photos usable? | **RapidOCR.** ~25× faster than PaddleOCR on CPU at similar confidence, clean install (accuracy was *not* compared token for token). Photos are usable: values read exactly on all 3 checked images (17/17 tokens). | 036 |
| 2 | Does Gemini cite valid word ids on a dense page? | **Yes.** 45/45 rows on the dense page, every cited value exact, every row on the right row, no truncation. On a real photo 14/14 values were exact; the *same-row check* was what failed, because of page tilt. | 037, 038 |
| 3 | Quota budget | 3.8 Flash at ~20 req/day would need **~12 days per full eval**. **Flash-Lite** (~500/day) cited the same value ids on all 4 comparable pages: **~0.5 day per full eval**. Eval size stays. | 039 |
| 4 | Licences MIT-compatible? | **Yes.** Every dependency and OCR weight file is MIT/BSD/Apache-2.0; no AGPL installed. | (034 holds) |
| 5 | Enough EkaCare lab reports? | **Yes.** 218 lab reports (+70 prescriptions) of 288. 8 of the first 10 were usable → ~170 candidates for 30–50 labelled. | — |
| 6 | Design changes | Request timeout; tilt-aware same-row check; unit text checked against the cited word; 503 handling; slice C reported by capture type; Windows short venv path. | 040, 041; design rev 7 |

## 1. OCR engine, and whether real photos are usable

On 10 EkaCare lab-report images, CPU only (`ocr_bakeoff.md`, `ocr_bakeoff_with_paddle.md`):

| Engine | Seconds / image | Mean confidence | Install |
|---|---|---|---|
| RapidOCR 3.10 (PP-OCR models on ONNX Runtime) | 8–24 alone (18–41 beside Paddle) | 0.984–0.999 | `pip`, worked first time |
| PaddleOCR 3.8 PP-OCRv5 (3 images) | **350, 678, 442** | similar (accuracy not checked) | crashed in oneDNN until `enable_mkldnn=False`; needed a short venv path (Windows MAX_PATH) |

Exact-token checks against the image (values, ranges, units, dates), RapidOCR only: eka_002 (phone photo) 6/6, eka_004 (digital) 5/5, eka_005 (digital) 6/6.
The same check was not run on Paddle's output during the spike; the final review ran it afterwards on eka_002 and got 4/6. Paddle splits words differently (190 words vs 128), so `3,700` and `Lakhs/cmm.` are not single tokens.

**What we saw in the data:** EkaCare mixes **digital renders** (eka_004, eka_005) and **phone photos of printouts** (eka_002,
tilted, uneven light). Both OCR well. Of the first 10 lab reports, eka_006 shows extra personal details (height, weight, marital
status) and was not sent to Gemini; eka_008 is a narrative histopathology report with no results table.

**Decision 036:** RapidOCR, chosen on speed (~25×) and install. Accuracy was not compared token for token; on the one image re-checked afterwards, Paddle's word splitting did worse for exact matching.

## 2. Does Gemini cite the right word ids?

Read A sends the page image plus `[id] text` for every word; Gemini returns rows citing word ids, never coordinates.
Grounding then checks: cited ids exist, label text similar (≥ 0.8), value **exactly** equal after normalisation (a number followed by another number, such as a range or a date, never matches), and label/value/unit on the same row.

| Page | Model | Rows | Recall vs truth | Value exact | Same row | Grounded | Latency s | Tokens in / out |
|---|---|---|---|---|---|---|---|---|
| synth_basic (12 rows) | 3.8 Flash ×2 runs* | 12 | 12/12 | 1.0 | 1.0 | 1.0 | 20, 127 | 2306 / 1063 |
| synth_dense (45 rows, 7.6 pt, 414 words) | 3.8 Flash ×2 runs* | 45 | 45/45 | 1.0 | 1.0 | 1.0 | 61, 122 | 5051 / 4137 |
| eka_002 (photo) | 3.8 Flash | 14 | not hand-labelled | 1.0 | 0.57 → **0.86** | 0.57 → **0.86** | 77 | 2419 / 1076 |
| eka_004 (digital) | 3.8 Flash | 1 | not hand-labelled | 1.0 | 1.0 | 1.0 | 74 | 2155 / 264 |
| eka_005 (digital) | 3.8 Flash | — | 503 on all 4 tries | | | | | |
| all 5 pages | **3.5 Flash-Lite** | same | same | 1.0 | same | same | **3–13** | +48–120% output tokens |
| eka_005 (digital) | 3.5 Flash-Lite | 12 | not hand-labelled | 1.0 | 1.0 | 1.0 | 5 | 3531 / 1795 |

"→" is after the page-tilt correction (decision 038). No `MAX_TOKENS` truncation on any page; JSON always complete. \*Run-to-run: only run 1's output was saved (run 2 hung before writing), so the evidence is the same row counts in `gemini_calls.jsonl`. Output tokens differed slightly (1063 vs 1083), so the text was *not* byte-identical. "Recall" means each true value appears among the extracted values; label pairing is covered by the grounding column.

**The real-photo finding.** On eka_002 every cited value was the correct word, but 6 of 14 rows failed the same-row check. The photo's
tilt varies down the page: about 1.4° at the top (the unit column sits ~60 px above its label, 2,528 px to the right, nearly half a row) and almost 0° at the
bottom (perspective or paper curl). The fix, written test first: estimate one tilt for the page as the median label-to-value/unit slope
(at least 3 rows, capped at ±2°; applied only to OCR'd photos, never to text-layer pages) and compare rows along that slope. Here it estimated 0.83°.
The 6 top rows now pass, but **the correction broke the 2 bottom rows (RDW-cv, RDW-sd)**, which had passed before: they are nearly level,
and a 0.83° correction pushes them out of line. 12/14 pass. Lesson: one page angle can make level rows fail. The product should use each OCR line's own angle
(RapidOCR returns rotated boxes), or straighten the image before OCR. All failures go to review, never to acceptance.

**What the ±2° cap does and doesn't guarantee** (from the final review). It keeps a next-row citation failing at this photo's geometry
(row pitch ~150 px). The final review also shifted every citation on both synthetic pages one row down, and nothing grounded. But the cap is an angle, not a fraction of the row pitch:
on a dense page (27 px pitch) 2° over ~860 px is more than a row, so a layout with value and unit far right could let a next-row value through
if the estimate were wrong. That's why the estimate is off for text-layer pages and needs at least 3 rows. Per-line angles remove the dependence on the model's own citations.

**Flash vs Flash-Lite.** 4 pages are comparable (eka_005 has no 3.8 Flash result). On every comparable page both models cited **the same value word ids**. Differences: on synth_basic Flash kept one glued value (`13.5g/dL`, no unit ids) where Lite split it (`13.5` + a cited unit word). On eka_002 label ids differ on all 14 rows, because
Lite appends the "Method: …" line to labels (the label check still passes), and unit text differs on 4/14. Where RapidOCR misread a unit ("gm/md", "ff"), 3.8 Flash copied
the OCR word as told, while Lite wrote what the image shows ("gm/dl", "fl"). So **unit text can't be trusted just because a word id was cited**:
it has to be checked against the cited word's own text, and a mismatch sends the row to review.

**Decision 037:** word-id provenance works, including on a 45-row page; no table-region splitting needed at this density.

## 3. Quota budget

**Limits.** The spike did not get official numbers; AI Studio shows them per account at <https://aistudio.google.com/rate-limit>.
Third-party reports for the free tier: **gemini-3.8-flash ≈ 5 RPM, 250k TPM, 20 RPD**; **gemini-3.5-flash-lite ≈ 15 RPM, 250k TPM, 500 RPD**.
*Unverified: the author should confirm in AI Studio; the conclusion holds unless Lite's daily limit is under ~200.*

**Measured per page:** input ≈ 3.1k tokens (mean of 5 pages); output ≈ 1.6k (3.8 Flash, 4 pages) / 2.5k (Lite, 5 pages). One read A call per page, plus
one bounded retry when any row fails grounding. Retry rate seen: 0 of 4 synthetic page-runs, 1 of 3 real pages, so planned at **10%
for synthetic, 100% for photos** (worst case). 503s: one outage window on 3.8 Flash in which all 4 retries of one page failed with "high demand". There was also one earlier 503 crash, before errors were logged. Lite had 0 of 5. That is too few events to estimate a rate. Whether 503s count against the daily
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
| gemini-3.8-flash (20 RPD) | **~12 days** | ~4 min of calls per day (20 at 5 RPM); 1–2 min latency each | fine |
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
| **Every Gemini call has a 180 s request timeout**; a timeout is retried like a 503, then rescheduled. | A call with no timeout hung the spike run for 8 hours. The final review showed the timeout fires against a silent socket. It also showed the first retry fix caught the wrong exception class (the SDK raises `httpx2` timeouts), now fixed and tested with the real class. The retry has not yet happened against the live API. | §5.1 Gemini client; §8 |
| **Same-row check corrects for page tilt** (median slope, ±2° cap) for images; production should use each OCR line's own angle (RapidOCR returns rotated boxes) or deskew before OCR. | Photo tilted up to ~1.4°: 6/14 correct rows failed; one page angle then broke 2 level rows. | §7; §8 |
| **Unit (and label) text comes from the cited words**, not the model's string; a mismatch routes to review. | Lite "corrected" OCR unit misreads from the image; Flash copied them. | §7 |
| **503 "high demand" is normal on the free tier**; the client spaces retries 30 / 90 / 180 s, then reschedules through `run_after`. It never silently switches model (that would change eval results). | One 3.8 Flash outage window failed all 4 tries of one page; an earlier 503 crashed the first run. Lite: 0 of 5. | §5.1; §8 |
| **Read A model: Flash-Lite**; 3.8 Flash on a 20-page comparison sample. | Quota table; same value word ids on all 4 comparable pages; 3–22× faster per page. | §5.1; §9; §12 |
| **OCR: RapidOCR.** | Bake-off. | §5.1 |
| **Slice C reported by capture type** (digital vs photo). | The dataset mixes both, and they behave differently in grounding. | §9 |
| **Windows dev: virtualenv at a short path.** | PaddleOCR and its dependencies hit MAX_PATH from a deep path; Docker is unaffected. | README |

Not changed: grounding by OCR word ids (037), images never auto-accept (017), the eval design (023), the licence (034).

## Issues found during the spike (for the video's "self-awareness" beat)

1. **The watermark leaked into values.** The diagonal "SYNTHETIC" watermark merged into a value ("Y0.21"): pdfminer's `upright` flag misses 30° text. Fixed by filtering characters on the text matrix.
2. **The dense report spilled to 2 pages.** Fixed with a 7.6 pt stylesheet (1 page, 414 words).
3. **PaddleOCR failed to install and run.** It hit Windows MAX_PATH, then crashed in oneDNN; even after both were worked around it took 5–11 min per image, and lost the bake-off.
4. **Gemini 503s crashed the first run.** Fixed with retries and backoff, test first.
5. **No request timeout.** One call hung a run for 8 hours. Fixed with a 180 s timeout, test first. The retry around it first caught the wrong exception class; the review found that, and it is fixed.
6. **The same-row check failed on tilted photos.** The model was right and our check was wrong. Tilt correction fixed 6 rows and broke 2 level ones, so the real fix is per-line angles.
7. **A tool overwrote a hand-edited file.** Re-running the licence script overwrote the hand-written conclusion in `licences.md`; restored from git.
8. **Value matching was a prefix match.** `4.5` grounded on the range word `4.5-11.0`, and `12` on a date. Found by the final review; a number followed by another number now never matches.
9. **A test passed without pinning its bug.** The pixel-scale test also passed on unscaled boxes. It now compares a box with pdfplumber × 200/72, and breaking the scale on purpose makes it fail.

## Final review and data-handling notes

An independent review of the whole branch (Claude Fable 5.2) found no critical issues and none that reverse a decision. It found 4 code or test defects
(items 5, 8, 9 above and three weaknesses in the tilt estimate) and 5 claims in an earlier version of this document that the evidence did not support.
All are fixed or reworded here; every committed read A result was re-scored with the fixed code and the rates are unchanged.

- **PII check.** The residual-PII check of eka_002, 004 and 005 before sending them to Gemini was done by Claude, on the author's delegation, by viewing
  each image (recorded in `eka_manifest.json`). The author should look at the three images once and confirm.
- **How often real images were sent.** The constraint "max 3 EkaCare images to Gemini" held as a set: the same 3 images. Each was sent more than once:
  eka_002 three times (the hung call, 3.8 Flash, Lite), and the others once or twice plus failed 503 attempts.
- **Call log.** Entries made before the review fix carry no model or timestamp. The model is known from run order: lines 1–10 are 3.8 Flash and 11–15
  are Flash-Lite. The hung call and the first 503 crash were never logged. New entries record both.
