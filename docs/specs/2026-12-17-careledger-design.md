# CareLedger — Design

*Bounded AI for parents' scattered medical reports: the model proposes, code checks, a human approves.*
Date: 2026-12-17 · Status: approved rev 6, updated to **rev 7 after the step 0 spike** ([findings](../spikes/2026-12-17-spike-findings.md); decisions 036–041) · Author: Viplav (with Claude; AI-assisted and AI-reviewed — every line must be defensible unaided)
Decision log: [`docs/decisions/`](../decisions/README.md) · Reviews: [first](../reviews/2026-12-17-architecture-review.md), [second](../reviews/2026-12-17-decision-challenge-review.md)

> Name "CareLedger" is a working title. 

---

## 1. Intent and why

**The problem (lived).** My parents' medical reports arrive from everywhere: WhatsApp forwards, several hospitals, diagnostic centres, email links, and paper. When a doctor asks "what's the HbA1c trend?", nobody in the family can answer quickly or confidently.

**Why I'm not demoing on my parents' reports.** The only AI I'm using is a free tier whose terms allow the provider to read submitted content. Not sending my family's health data there is itself a governance decision — and the system enforces it (§3). Said in the first 30 seconds of the video.

**Why existing tools fall short (as far as I found).** Eka Care parses reports into trends but uploads are manual and I found no per-value provenance or reviewer trail. DRiefcase, Kept, MedNode accept WhatsApp/email forwards but file documents rather than extracting values. ABHA links documents, not chartable values. I found nothing that handles duplicates or keeps an audit trail of who approved what.

**The point of this build.** Submission for *Build at Damco* (Engineer track: public repo + 5–10 min video), which scores problem identification, technical understanding, scoping and self-awareness. Damco sells *governed agentic AI* (document intake, extraction, human-in-the-loop, audit), mainly for insurance. This project shows that pattern as **bounded agency**: the model's authority is limited to proposing values and one self-correction attempt (§5); code decides what is trustworthy; a human decides what is true. (Where a freer agent would fit later: chasing missing reports from labs, with approval on every outbound action.)

**Core promise:**
> Every number shown to a doctor traces back to a highlighted spot on the original report and a human approval.

Timeline and other views may show *auto-checked* values, always visibly labelled as not yet human-approved.

## 2. Goals, non-goals, anti-goals

**Core goals (v1)**
1. Ingest reports from **web upload** and a **WhatsApp adapter** (signed webhook + simulator; live Meta wiring is stretch) into one pipeline.
2. Extract **lab analytes** with **provenance** (page + word boxes); normalise **~15–20 common analytes** to LOINC and canonical units.
3. **Route by risk**: auto-accept only values passing every gate (§7); everything else to a **review queue** showing the source crop.
4. Detect **duplicates**; group pages into **reports** (incl. multi-photo reports); assign reports to the right **parent**.
5. Per-parent **timeline** and a printable **doctor brief** of human-verified facts.
6. **Append-only, hash-chained audit log** with real actors (two seeded local users).
7. **Honest, measured accuracy** with confidence intervals (§9).
8. **Resilience you can demo**: idempotent steps, fenced leases, retries, dead-letter, crash resume, quota-aware waiting.
9. **Per-document trace**: one row per step attempt — timings, model calls, gate outcomes, retry reasons.

**Stretch** — live WhatsApp (Meta), medications, cited Q&A, email intake.

**Non-goals:** private patient data (§11 describes the swap); diagnosis or advice; prescriptions (EkaCare prescriptions filtered out); non-English reports (Hindi/regional scripts); handwriting; ABHA; multi-tenant SaaS; mobile app; hosted deployment.

**Anti-goals:** showing an unverified number as human-approved · sending any file outside the approved sources to Gemini · an LLM deciding a value's fate without code checks · LLM coordinates as provenance · an eval that grades itself.

## 3. Constraints
- Solo, no deadline. Python + TypeScript. Windows 11 dev machine.
- **AI: Gemini API free tier only.** Its terms say unpaid content may be used to improve products, human reviewers may read it, and sensitive/personal information should not be submitted.
- **Data: Indian only, two approved sources:**
  1. **Synthetic reports** generated here; test names, units, ranges sampled from **EkaCare NidaanKosha-100k** (CC BY-SA 4.0). NidaanKosha was itself extracted by an LLM, so the 15–20 chosen analytes' LOINC codes, units and ranges are **hand-verified against LOINC** before use.
  2. **EkaCare parsing validation set** (MIT, real PII-redacted Indian images). Fetched by script, never committed. **Only the 30–50 hand-labelled lab-report images are ever sent to Gemini**, each checked for residual PII during labelling; the rest are never sent.
- **Approved-source guard (an accident guard, not security):** synthetic pages carry a signed QR (secret in `.env`; anyone who clones can sign pages — stated) and public files are approved by SHA-256 in a manifest that records the PII-check result. Intake rejects anything else; the Gemini client re-checks.
- **Quota budget:** a table of pages × calls/page × eval runs vs current free-tier limits is produced in the spike (§10) from AI Studio's live numbers. If one full eval needs more than ~1 day of quota, the eval shrinks. **Spike result (rev 7):** one full eval ≈ 240 calls ≈ 0.5 day on Flash-Lite vs ~12 days on 3.8 Flash, so read A uses Flash-Lite and the eval keeps its size (039).
- **Licences:** code under **MIT**; generated fixtures and `analytes.csv` under **CC BY-SA 4.0** with NidaanKosha + LOINC attribution, in `data/` with its own LICENSE.

## 4. Approaches considered
| | Approach | Trade-off | Decision |
|---|---|---|---|
| **A** | Python pipeline (FastAPI + Postgres job runner + OCR + Gemini) with a React/TypeScript review UI | Best OCR/eval tooling, OCR local and free | **Chosen** |
| B | All-TypeScript, cloud OCR | Second cloud provider, per-page cost | Rejected |
| C | Autonomous LLM agent drives the pipeline | Model decides the fate of health data | Rejected |

## 5. Architecture

```
 WhatsApp adapter (signed webhook, ack 200, enqueue; simulator for tests) ─┐
 Web upload ───────────────────────────────────────────────────────────────┼─► Intake
                                                                           │   approved source? (QR or manifest)
                                                                           │   sha256 → document (+ duplicate link)
                                                                           ▼
               Postgres job runner (steps, SKIP LOCKED, fenced leases, run_after)
  1 fetch media
  2 pages: render, rotation, password-protected → ask caregiver
  3 words: text layer (sanity-checked) or OCR (CPU) for images/hybrid regions
  4 read A — Gemini: page image + id-tagged words → doc type, header (patient, lab, dates), rows with per-field word ids
  5 ground: ids exist · normalised exact token match (§7) · same row (row clustering #1)
       └─ on failure: ONE bounded retry with the failure reasons fed back (logged in trace)
  6 read B — text-layer pages: deterministic table parser (row clustering #2, independent)
             image pages: none (they always go to review)
  7 normalise: exact alias → LOINC (fuzzy = suggestion only); value_type; hand-written unit table
  8 validate: plausibility, printed flag vs printed range, dates
  9 group pages into reports (header match across pages/documents; "same report?" when unsure)
 10 resolve patient → match | ask caregiver
 11 content signature → duplicate / amended
 12 route each fact
   per-step retries · dead-letter after N · quota waits via run_after · one trace row per attempt
                                                                           ▼
   facts ◄──► Review UI (one at a time, keyboard, crop)   audit_events (hash chain, per-document HMAC)
   Timeline · Doctor brief (verified only) · Document trace · Eval report
```

### 5.1 Components
- **Backend:** Python 3.12, FastAPI, Postgres 16, SQLAlchemy + Alembic; the runner's queue queries in raw SQL.
- **Job runner:** `steps` table (document_id, step, status, attempts, run_after, lease_until, **lease_token**, last_error, output_ref) worked by `SELECT … FOR UPDATE SKIP LOCKED`. Every completing write is fenced: `UPDATE … WHERE lease_token = :mine` (a zombie worker past its lease cannot commit). Steps idempotent, pass references not payloads. Tested by killing a worker mid-step. Alternative not taken: procrastinate (named on camera).
- **PDF library:** **pypdfium2** (rendering) + **pdfplumber** (words with boxes), behind `WordSource`; permissive licences (Apache-2.0/BSD and MIT — re-verified in the spike) so the code can be **MIT**. PyMuPDF rejected: AGPL-3.0 would make the whole public repo AGPL (decision 034).
- **OCR:** CPU in the container (no GPU passthrough on Windows Docker). **RapidOCR** (PP-OCR models on ONNX Runtime, Apache-2.0): 8–24 s per image vs 350–678 s for PaddleOCR at similar confidence (036).
- **Read A — Gemini free tier:** **gemini-3.5-flash-lite** (config; 039), with gemini-3.8-flash run on a fixed 20-page comparison sample. Temperature 0, schema-constrained output, `finish_reason` checked, long pages split by table region, document text treated as data (prompt-injection guard). Gemini boxes never used.
- **Read B:** deterministic table parser for text-layer pages, with its **own row clustering** (independent of the grounding gate). No second read for images (they can't auto-accept, so it would spend quota without changing routing).
- **Gemini client:** rate limiter; **180 s request timeout** (040); separate handling of 429 per-minute vs per-day, 503 and timeouts (retry after 30/90/180 s, then reschedule via `run_after`; never a silent model switch), safety blocks, empty candidates; approved-source re-check; cache keyed by (document_id, page, image_sha256, model, prompt_hash, schema_version, generation_config) — purgeable per document.
- **Normalisation:** `analytes.csv` (15–20 hand-verified LOINC codes) + `synonyms.yaml`; only exact alias matches can auto-accept; `value_type` numeric | qualitative | censored | range; hand-written unit table.
- **UI: Vite + React + TypeScript single-page app** (decision 034) — TanStack Router (typed routes) and TanStack Query (server state, cache invalidation after each review action); **API types generated from FastAPI's OpenAPI schema** (`openapi-typescript`) so backend and UI share one typed contract and drift fails the build; crop overlays as plain SVG over the page image; keyboard review via a small hotkey hook; trends with a lightweight chart library (Recharts); doctor brief as a print-CSS route. No Next.js: no SEO/SSR needs, and its server features would duplicate FastAPI. Screens: Inbox (pipeline status, dead-letter), Review, Timeline, Doctor brief, Document trace. Tripwire: if the UI exceeds ~25% of build time, simplify.
- **Users:** two seeded local users (e.g. "Viplav", "Sibling") with simple session login, so `reviewed_by` and audit `actor` are real.
- **Storage:** local filesystem blobs (encryption described in §11, not built).
- **Runtime:** Docker Compose (`api`, `worker`, `postgres`, `ui` — static build served by nginx, or by FastAPI in demo mode); tunnel only if live WhatsApp is done. **Demo mode** replays from a warmed cache.

### 5.2 Interfaces
`IntakeAdapter` (upload, whatsapp) · `WordSource` (text_layer, ocr) · `Extractor` (gemini; a retention-safe/local provider for private data is one class) · `SecondReader` (table_parser) · `SourceGuard` (qr_hmac, dataset_manifest).

## 6. Data model

- `users` — id, name.
- `documents` — id, channel, channel_message_id (unique per channel), sender, sha256 (not unique), duplicate_of, source (synthetic | public_dataset), source_ok, hmac_key (random per document; deleted on erasure), page_count, blob_ref, received_at, status.
- `pages` — document_id, page_no, image_ref, rotation, word_source, text_layer_ok.
- `words` — page_id, word_id, text, norm_text, bbox, ocr_confidence. (No shared `row_id`: each consumer clusters rows itself.)
- `reports` — id, patient_id (nullable), lab_name, layout_fingerprint, collection_date, report_date, content_signature, amends (nullable).
- `report_pages` — report_id, page_id, order. (A report may span pages from several documents, e.g. two WhatsApp photos; a document may hold several reports.)
- `patients` — id, display_name, name_variants[], sex, birth_year.
- `facts` — id, report_id, page_id, loinc, label_raw, value_raw, value_type, value_num, unit_raw, unit_canonical, value_canonical, range_raw, ref_low, ref_high, flag_raw, provenance JSON {word_ids per field, bbox}, read_a JSON, read_b JSON, gates JSON {name: pass|fail|n/a, detail}, status, supersedes, reviewed_by, reviewed_at, version.
- `review_items` — fact_id or question (patient match, same report?, password, unknown analyte, new layout), reason, resolved_by, resolved_at.
- `layouts` — fingerprint, clean_verified_reports, trusted (bool), revoked_at.
- `steps` (§5.1) · `step_attempts` (trace: one row per attempt — step, started/ended, model, tokens, outcome, retry_reason).
- `audit_events` — id, ts, actor, action, entity_ref, before_hmac, after_hmac, reason, prev_hash, hash.
- `allowed_senders`, `llm_cache` (§5.1).

**Fact lifecycle**
```
extracted ─► auto_accepted ─┐
          └► needs_review ──┼─► verified ─► superseded (by a correcting fact)
                            └─► rejected
any non-final ─► suppressed_duplicate
patient or report regrouping ─► facts return to needs_review (audited)
```
Timeline: `verified` + `auto_accepted` (labelled). **Doctor brief: `verified` only**, with a one-at-a-time confirm walk-through for needed auto-checked facts. Concurrent reviewers: version check.

**Layout trust:** a fingerprint (lab name + header words + column bands, band width tunable) becomes trusted after **k = 3** reports fully verified with zero corrections; **any later human correction on that layout revokes trust**.

## 7. Key rules

**Token normalisation for exact matching** (unit-tested table): strip Indian digit grouping ("1,50,000" → 150000); split glued units ("13.5g/dL" → 13.5 + g/dL, "7.2%" → 7.2 + %); separate trailing flags ("12.5 H"); keep comparators as part of a censored value ("<0.01"); unify unicode minus/µ. Matching compares normalised tokens exactly — never fuzzy for numbers.

**Auto-accept requires ALL gates:** approved source · grounded (ids exist, exact normalised match, same row — compared along the page's tilt, 038) · read B agrees · exact alias LOINC · unit valid · value plausible · printed flag consistent · layout trusted · patient resolved · report grouping certain · **text-layer page** (images never auto-accept).
**Text comes from the evidence:** stored label and unit text are the cited words' own text; if the model's string disagrees with the cited word, the row goes to review with both shown (041).
**Always review:** images, abnormal values, censored/qualitative values, untrusted layout, unknown analyte, patient or grouping ambiguity, low OCR confidence.

Duplicates, dates (collection date, DD/MM), lab-printed ranges, safety copy: as before — duplicates linked or suppressed; amendments reviewed; a re-photo with one OCR difference may look "amended", which is safe because it goes to review.

**Audit log:** values stored as `HMAC(document key, value)`; erasing a document deletes its key (crypto-erasure without depending on patient resolution). Appends serialised by advisory lock in the same transaction as the state change; app role can't UPDATE/DELETE; head hash anchored to a file **on the same disk** (stated: tamper-evident, not tamper-proof).

**Erasure:** blobs, pages, words, facts, report links, cache entries, step outputs, document key; then an audit event.

## 8. Failure modes
| Failure | Behaviour |
|---|---|
| LLM invents a value / takes the next row's value | Grounding fails → one bounded retry with reasons → still failing → review |
| Shared row-clustering bug | Two independent clusterings (gate vs parser) must agree |
| OCR misreads a photo | Images never auto-accept; reviewer sees the crop |
| Fuzzy analyte match | Suggestion only → review |
| Multi-photo report / multi-report PDF | Pages grouped into reports by header; "same report?" when unsure |
| Duplicate / amended | Linked or suppressed; amendments reviewed |
| Worker killed / zombie worker after lease expiry | Lease expires → resume; fenced writes reject the zombie |
| Gemini call hangs | 180 s timeout → retried like a 503 → rescheduled (040; the spike hung 8 h without it) |
| Tilted / curled phone photo | Same-row check along the page tilt (±2° cap keeps next-row values failing); residual failures go to review (038) |
| Quota 429 (minute/day), 503, safety block, truncated JSON | Scheduled via run_after / dead-letter with reason / page split |
| Model renamed or withdrawn | Config; eval re-run before switching; cache keyed by model |
| File from outside approved sources | Rejected; never sent to Gemini; audited |
| Password-protected PDF, mojibake, rotated, hybrid, cross-page table | Ask / OCR fallback / rotate / OCR regions / header carry-over |
| Prompt injection in a document | Data-not-instructions, schema output, gates still apply |
| Layout drifts after being trusted | First human correction revokes trust |
| Reviewer rubber-stamps | One-at-a-time review; limitation stated (reviewer error not measured) |
| Audit row tampered | `verify_chain` reports first broken link / anchor mismatch |

## 9. Evaluation

**Headline:** per slice, the **critical-error rate among facts shown to the user** (auto-accepted facts, and verified facts in a simulated-review run), with **95% confidence intervals bootstrapped by document**, reported **next to the review rate** and the **share of facts eligible for auto-accept**. (Expected: images → 0% auto-accept.) Zero errors in N facts is reported as "upper bound ≈ 3/N", not as "0%".

**Slices:** (A) synthetic, development layouts; (B) synthetic, held-out layouts — **temporal holdout**: the repo is tagged at "parser frozen", *then* held-out layouts are written, ideally from layout descriptions written by someone else; (C) real EkaCare lab reports, 30–50 hand-labelled blind (single labeller; stated), **reported overall and by capture type (digital / photo)** (041). Read A runs on Flash-Lite; 3.8 Flash on a fixed 20-page sample is reported alongside (039).

**Secondary — fault injection:** errors injected at the **word layer** (OCR-style digit/decimal corruption) and into **both reads** (correlated shifts), as well as read A alone; reports the catch rate **and publishes every fault that got through**. If it is 100% on the first run, it is reported as a sanity check, not a result.

**Also:** field-level P/R/F1; A/B agreement on text pages; QR survival on photo variants; latency and quota per page; run-to-run variance (once, uncached). **Dropped:** LLM-judge rubric scoring (weak, costs quota).

**Stated limitations:** synthetic PDFs have perfect text layers (real lab PDFs are messier); n = 3 held-out layouts; small single-labeller real slice.

**Output:** `make eval` → `eval/RESULTS.md`.

## 10. Build order
0. **Spike — done** ([findings](../spikes/2026-12-17-spike-findings.md)). Was: **(1–2 days, throwaway):** one synthetic PDF and one EkaCare image end to end through OCR → Gemini read A (word ids on a dense page) → grounding. Measure OCR quality (PaddleOCR vs RapidOCR), word-id reliability, and quota per page → quota budget table. Findings logged; design adjusted before step 1.
1. Dataset fetch + manifest + PII-check field; generator + signed QR; job runner with fencing; upload intake; users.
2. Pages/words → read A → grounding + bounded retry → review UI → timeline; **stub patient picker; minimal doctor brief**; audit chain from the first state change.
3. Read B, normalisation, validators, routing, trace view.
4. Eval: slices, temporal holdout, CIs, fault injection.
5. Report grouping, duplicates/amendments, patient resolution, layout trust.
6. Resilience demos, demo mode.
7. WhatsApp adapter + simulator. 8. Stretch.

**Video:** follow **one value** from a WhatsApp photo to the doctor brief (review with crop → approve → brief); then a text-PDF value auto-accepted with every gate shown; failure demos: misaligned value caught, duplicate suppressed, worker killed and resumed; eval headline with CIs and review rate; tradeoffs; what's broken.

## 11. Threat model, private data and scale (described, not built)
- **Threats:** wrong value reaching a doctor (gates, review, verified-only brief); duplicate points (dedupe); prompt injection (data-not-instructions, schema, gates); history tampering (hash chain + anchor, same-disk caveat); private data to a free API (approved-source accident guard); reviewer fatigue (one-at-a-time; not measured).
- **For private family data:** retention-safe provider or local model behind `Extractor`; encryption at rest; consent records; replace the source guard with a policy check; reviewer-error sampling.
- **At volume:** queue service; per-lab layout libraries; reviewer assignment; cost per verified fact.

## 12. Builder's call
Schema details; UI styling; prompt wording; thresholds (tuned on dev only); the 15–20 analytes and ~8 fictional layouts; k for layout trust (default 3).
