# CareLedger — Design

> **Rev 8 (2026-12-19):** reworded to the glossary in [CONTEXT.md](../../CONTEXT.md) and brought in line with the code after step 10. Substance unchanged except where step 10's decisions (071–075) changed it; the git history keeps rev 7's wording.

*Bounded AI for a family's scattered lab reports: the model proposes, code checks, a caregiver verifies.*
Date: 2026-12-17 · Status: approved rev 6, updated to rev 7 after the step 0 spike ([findings](../spikes/2026-12-17-spike-findings.md); decisions 036–041), **rev 8 after step 10** (decisions 071–075) · Author: Viplav (with Claude; AI-assisted and AI-reviewed — every line must be defensible unaided)
Decision log: [`docs/decisions/`](../decisions/README.md) · Reviews: [first](../reviews/2026-12-17-architecture-review.md), [second](../reviews/2026-12-17-decision-challenge-review.md)

> Name "CareLedger" is a working title. 

---

## 1. Intent and why

**The problem (lived).** My parents' medical reports arrive from everywhere: WhatsApp forwards, several hospitals, diagnostic centres, email links, and paper. When a doctor asks "what's the HbA1c trend?", nobody in the family can answer quickly or confidently.

**Why I'm not demoing on my parents' reports.** The only AI I'm using is a free tier whose terms allow the provider to read submitted content. Not sending my family's health data there is itself a governance decision — and the system enforces it (§3). Said in the first 30 seconds of the video.

**Why existing tools fall short (as far as I found).** Eka Care parses reports into trends but uploads are manual and I found no per-value grounding or caregiver trail. DRiefcase, Kept, MedNode accept WhatsApp/email forwards but file documents rather than reading out values. ABHA links documents, not chartable values. I found nothing that handles resent reports or keeps an audit log of who verified what.

**The point of this build.** Submission for *Build at Damco* (Engineer track: public repo + 5–10 min video), which scores problem identification, technical understanding, scoping and self-awareness. Damco sells *governed agentic AI* (document intake, extraction, human-in-the-loop, audit), mainly for insurance. This project shows that pattern as **bounded agency**: the model's authority is limited to proposing values and one re-ask (§5); code decides what is trustworthy; a caregiver decides what is true. (Where a freer agent would fit later: chasing missing reports from labs, with approval on every outbound action.)

**Core promise:**
> Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification.

The timeline and other views may show *auto-checked* values, always visibly labelled as not yet verified by a person.

## 2. Goals, non-goals, anti-goals

**Core goals (v1)**
1. Take in reports from **web upload** and a **WhatsApp adapter** (signed webhook + simulator; live Meta wiring is stretch) into one pipeline.
2. Read **lab test values**, each **grounded** (page + word boxes); normalise **~15–20 common tests** to LOINC and canonical units.
3. **Route by risk**: auto-check only values passing every gate (§7); everything else goes to the **review queue** showing the page crop.
4. Detect **repeated files** and **resent reports**; form pages into **reports** (incl. reports sent as several photos); assign reports to the right **patient**.
5. Per-patient **timeline** and a printable **doctor brief** of verified values.
6. **Append-only, hash-chained audit log** with real actors (two seeded local caregivers).
7. **Honest, measured accuracy** with confidence intervals (§9).
8. **Resilience you can demo**: idempotent steps, fenced leases, attempts with backoff, "could not be read", crash resume, quota waits.
9. **Per-document trace**: one row per step attempt — timings, model calls, gate outcomes, retry reasons.

**Stretch** — live WhatsApp (Meta), medications, cited Q&A, email intake.

**Non-goals:** private patient data (§11 describes the swap); diagnosis or advice; prescriptions (EkaCare prescriptions filtered out); non-English reports (Hindi/regional scripts); handwriting; ABHA; multi-tenant SaaS; mobile app; hosted deployment.

**Anti-goals:** showing an unverified value as verified · sending any document that is not an approved source to Gemini · an LLM deciding a value's fate without code checks · LLM coordinates as grounding · an eval that grades itself.

## 3. Constraints
- Solo, no deadline. Python + TypeScript. Windows 11 dev machine.
- **AI: Gemini API free tier only.** Its terms say unpaid content may be used to improve products, human reviewers may read it, and sensitive/personal information should not be submitted.
- **Data: Indian only, two approved sources:**
  1. **Synthetic reports** generated here; test names, units, ranges sampled from **EkaCare NidaanKosha-100k** (CC BY-SA 4.0). NidaanKosha was itself extracted by an LLM, so the 15–20 chosen tests' LOINC codes, units and ranges are **hand-verified against LOINC** before use.
  2. **EkaCare parsing validation set** (MIT, real PII-redacted Indian images). Fetched by script, never committed. **Only the 30–50 hand-labelled lab-report images are ever sent to Gemini**, each given a privacy check during labelling; the rest are never sent.
- **Source guard (an accident guard, not security):** synthetic pages carry a signed test code (secret in `.env`; anyone who clones can sign pages — stated) and public images are approved by SHA-256 in a manifest that records the privacy check's result. Intake refuses anything else (status `refused`); the Gemini client re-checks.
- **Quota budget:** a table of pages × calls/page × eval runs vs current free-tier limits is produced in the spike (§10) from AI Studio's live numbers. If one full eval needs more than ~1 day of quota, the eval shrinks. **Spike result (rev 7):** one full eval ≈ 240 calls ≈ 0.5 day on Flash-Lite vs ~12 days on 3.8 Flash, so the model read uses Flash-Lite and the eval keeps its size (039).
- **Licences:** code under **MIT**; generated fixtures and the test table under **CC BY-SA 4.0** with NidaanKosha + LOINC attribution, in `data/` with its own LICENSE (which also carries the MIT notice for labels and manifest derived from the EkaCare set).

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
                                                                           │   source guard (test code or manifest)
                                                                           │   sha256 → document (+ repeat_of link)
                                                                           ▼
               Postgres job runner (steps, SKIP LOCKED, fenced leases, run_after)
  1 fetch media
  2 pages: render, rotation, password-protected → ask caregiver (as designed)
  3 words: text layer (sanity-checked) or OCR (CPU) for photos/hybrid regions
  4 model read — Gemini: page image + id-tagged words → doc type, header (patient, lab, dates), rows with per-field word ids
  5 ground: ids exist · normalised exact token match (§7) · same row (row clustering #1)
       └─ on failure: ONE re-ask with the failure reasons fed back (logged in trace)
  6 table read — text pages: rule-based table parser (row clustering #2, independent)
               photos: none (they always go to review)
    pixel read — text pages: OCR of the page image under each value (the third read, 073)
  7 normalise: exact alias → LOINC (fuzzy = suggestion only); value_type; hand-written unit table
  8 validate: plausible range, lab flag vs reference range, dates (collection date grounded)
  9 form pages into reports (header match across pages/documents; "same report?" when unsure)
 10 resolve patient → match | ask caregiver
 11 content signature → resent report / amendment
 12 route each value
   attempts with backoff · could not be read after N · quota waits via run_after · one trace row per attempt
                                                                           ▼
   report_values ◄──► Review UI (one at a time, keyboard, crop)   audit_events (hash chain, per-document key)
   Timeline · Doctor brief (verified only) · Document trace · Eval report
```

### 5.1 Components
- **Backend:** Python 3.12, FastAPI, Postgres 16, SQLAlchemy + Alembic; the runner's queue queries in raw SQL.
- **Job runner:** `steps` table (document_id, step, status, attempts, run_after, lease_until, **lease_token**, last_error, output_ref, deferrals) worked by `SELECT … FOR UPDATE SKIP LOCKED`. Every completing write is fenced: `UPDATE … WHERE lease_token = :mine` (a zombie worker past its lease cannot commit). Steps idempotent, pass references not payloads. Tested by killing a worker mid-step. A failed attempt is tried again with backoff (5 attempts: 10 s / 30 s / 2 min / 10 min); a step that gives up marks its document **"Could not be read"** (status `dead`) in the same fenced transaction, with the reason shown, and it can be put back in the queue. A **quota wait** is not a failure and spends no attempt (attempt outcome `deferred`); quota waits give up 72 h after the first. Alternative not taken: procrastinate (named on camera).
- **PDF library:** **pypdfium2** (rendering) + **pdfplumber** (words with boxes), behind `WordSource`; permissive licences (Apache-2.0/BSD and MIT — re-verified in the spike) so the code can be **MIT**. PyMuPDF rejected: AGPL-3.0 would make the whole public repo AGPL (decision 034).
- **OCR:** CPU in the container (no GPU passthrough on Windows Docker). **RapidOCR** (PP-OCR models on ONNX Runtime, Apache-2.0): 8–24 s per image vs 350–678 s for PaddleOCR at similar confidence (036). A text layer over a full-page image (a scanner app) counts as a photo.
- **Model read — Gemini free tier:** **gemini-3.5-flash-lite** (config; 039); gemini-3.8-flash on a fixed 20-page comparison sample is kept behind `--flash-sample`. Temperature 0, schema-constrained output, `finish_reason` checked (a truncated answer marks the page unreadable; splitting long pages is later work), document text treated as data (prompt-injection guard). Gemini boxes never used.
- **Table read:** rule-based table parser for text pages, with its **own row clustering** (independent of the grounding gate). No table read for photos (they can't be auto-checked, so it would spend quota without changing routing).
- **Pixel read:** on text pages, OCR of the page image under each value's box; it imports neither the model read nor the table read, and catches a fault in the PDF's own text that fools both (`pixels_agree`, 073).
- **Gemini client:** rate limiter; **180 s request timeout** (040); separate handling of 429 per-minute vs per-day (quota wait via `run_after`; never a silent model switch), 503 and timeouts (a failed attempt, retried by the runner's backoff), 400/401/403/404 or a missing key (give up at once with a plain reason), safety blocks, empty candidates; approved-source re-check; cache keyed by (document_id, page, image_sha256, model, prompt_hash, schema_version, generation_config) — purgeable per document.
- **Normalisation:** the test table (15–20 hand-verified LOINC codes) + `synonyms.yaml`; only exact alias matches can be auto-checked; `value_type` numeric | qualitative | censored | range; hand-written unit table.
- **UI: Vite + React + TypeScript single-page app** (decision 034) — TanStack Router (typed routes) and TanStack Query (server state, cache invalidation after each review action); **API types generated from FastAPI's OpenAPI schema** (`openapi-typescript`) so backend and UI share one typed contract and drift fails the build; crop overlays as plain SVG over the page image; keyboard review via a small hotkey hook; trends with a lightweight chart library (Recharts); doctor brief as a print-CSS route. No Next.js: no SEO/SSR needs, and its server features would duplicate FastAPI. Screens: Inbox (pipeline status, quota waits, "could not be read"), Review, Timeline, Doctor brief, Document trace. Tripwire: if the UI exceeds ~25% of build time, simplify.
- **Caregivers:** two seeded local users (e.g. "Viplav" and a second family member) with simple session login, so `reviewed_by` and audit `actor` are real.
- **Storage:** local filesystem blobs (encryption described in §11, not built).
- **Runtime:** Docker Compose (`api`, `worker`, `postgres`, `ui` — static build served by nginx, or by FastAPI in demo mode); tunnel only if live WhatsApp is done. **Demo mode** replays the demo pack.

### 5.2 Interfaces
`IntakeAdapter` (upload, whatsapp) · `WordSource` (text_layer, ocr) · `Extractor` (gemini; a retention-safe/local provider for private data is one class) · `SecondReader` (table_parser) · `SourceGuard` (qr_hmac, dataset_manifest).

## 6. Data model

- `users` — id, name (the caregivers).
- `documents` — id, channel, channel_message_id (unique per channel), family_phone, sha256 (not unique), repeat_of, source (synthetic | public_dataset), source_ok, reject_reason, hmac_key (the document key: random per document; destroyed on erasure), page_count, blob_ref, received_at, status (received | refused | processing | done | dead | erased).
- `pages` — document_id, page_no, image_ref, rotation, word_source, text_layer_ok, header.
- `words` — page_id, word_id, text, norm_text, bbox, ocr_confidence. (No shared `row_id`: each consumer clusters rows itself.)
- `reports` — id, patient_id (nullable), lab_name, layout_fingerprint, collection_date, report_date, header_name, content_signature, resent_of (nullable), amends (nullable).
- `report_pages` — report_id, page_id, order. (A report may span pages from several documents, e.g. two WhatsApp photos; a document may hold several reports.)
- `patients` — id, display_name, name_variants[], sex, birth_year.
- `report_values` — id, report_id, page_id, loinc, label_raw, value_raw, value_type, value_num, unit_raw, unit_canonical, value_canonical, range_raw, flag_raw, label_text, unit_text, provenance JSON {word_ids per field, bbox}, model_read JSON, table_read JSON, gates JSON {name: pass|fail|n/a, detail}, status, replaces, reviewed_by, reviewed_at, version.
- `review_queue` — a value to check, or a question or page: kind (value | patient | grouping | unreadable_page), reason, resolved_by, resolved_at.
- `layouts` — fingerprint, clean_verified_reports, trusted (bool), revoked_at.
- `steps` (§5.1) · `step_attempts` (trace: one row per attempt — step, started/ended, outcome ok | error | lease_lost | deferred, error) · `llm_calls` (model, tokens, latency, finish_reason per call).
- `audit_events` — id, ts, actor, action, entity_ref, before_hmac, after_hmac, reason, prev_hash, hash.
- `family_phones`, `llm_cache` (§5.1). A stranger's WhatsApp number is never kept: only a keyed hash, so repeats can be counted.

**Value lifecycle**
```
extracted ─► auto_checked ─┐
          └► needs_review ─┼─► verified ─► replaced (by a correcting value or an amendment)
                           └─► rejected
any non-final ─► already_shown
patient or report regrouping ─► values return to needs_review (audited)
```
Timeline: `verified` + `auto_checked` (labelled). **Doctor brief: `verified` only**; each test says when a newer value of it is not yet checked by a person, and shows the reference range and lab flag (decision 010's confirm step, built in step 10). Concurrent caregivers: version check.

**Layout trust:** a fingerprint (lab name + header words + column bands, band width tunable) becomes trusted after **k = 3** clean reports (every value, at least 5 of them, verified with no correction and no rejection); **any later correction or rejection on that layout revokes trust**, except a "Duplicate row" rejection of a repeated row, which keeps trust but leaves the report not clean.

## 7. Key rules

**Token normalisation for exact matching** (unit-tested table): strip Indian digit grouping ("1,50,000" → 150000); split glued units ("13.5g/dL" → 13.5 + g/dL, "7.2%" → 7.2 + %); separate trailing lab flags ("12.5 H"); keep comparators as part of a censored value ("<0.01"); unify unicode minus/µ. Matching compares normalised tokens exactly — never fuzzy for numbers.

**Auto-checked requires ALL 14 gates** (`route.GATES`); a gate that cannot apply counts as not passed:
1. `approved_source` — the document passed the source guard.
2. `grounded` — word ids exist, exact normalised match, same row (compared along the page's tilt, 038).
3. `unit_matches_evidence` — the stored unit is the cited word's own text (041).
4. `table_read_agrees` — the table read found the same row and value.
5. `exact_alias_loinc` — the printed test name is an exact alias of a LOINC-coded test.
6. `unit_valid` — the unit is in the unit table.
7. `value_plausible` — inside the test's plausible range.
8. `flag_consistent` — the lab flag agrees with the reference range, in both reads.
9. `dates_valid` — dates parse and agree, and the collection date is grounded on the page.
10. `layout_trusted` — the layout is trusted.
11. `patient_resolved` — the report's patient is known.
12. `grouping_certain` — no open "same report?" question and no amendment conflict.
13. `text_layer_page` — a text page (photos are never auto-checked).
14. `pixels_agree` — the third read: OCR of the page's pixels under the value says the same value (073).

**Text comes from the evidence:** stored test name and unit text are the cited words' own text; if the model's string disagrees with the cited word, the row goes to review with both shown (041).
**Always review:** photos, abnormal values (by either read, including a value on a strict bound), censored/word results, values moved to another report or patient, low OCR confidence; untrusted layout and unknown test go to review through their gates.

Resent reports, dates (collection date, DD/MM), lab-printed ranges, safety copy: as before — resent reports linked and their values already shown; amendments reviewed; a re-photo with one OCR difference may look like an amendment, which is safe because it goes to review.

**Audit log:** values stored as `HMAC(document key, value)`; erasing a document destroys its key (crypto-erasure without depending on patient resolution). Appends serialised by advisory lock in the same transaction as the state change; a database trigger refuses UPDATE/DELETE/TRUNCATE on the log — the owning role could switch the trigger off, and a separate app role is later work; head hash anchored to a file **on the same disk** (stated: tamper-evident, not tamper-proof; without the anchor, removed recent entries can't be detected).

**Erasure (built, decision 074):** `python -m careledger.erase <document_id>` removes, in one transaction, pages, words, reports and their values, review items, steps and attempts, model calls and cached answers, WhatsApp inbox and reply rows; then the page images and stored file (kept only while a repeated file shares it); then destroys the document key and writes one `document.erased` audit event with counts only. The document row stays as a tombstone (status `erased`).

## 8. Failure modes
| Failure | Behaviour |
|---|---|
| LLM invents a value / takes the next row's value | Grounding fails → one re-ask with reasons → still failing → review |
| Shared row-clustering bug | Two independent clusterings (gate vs table read) must agree |
| Fault in the PDF's own text (fools both reads) | Pixel read under the value disagrees → review (073) |
| OCR misreads a photo | Photos are never auto-checked; caregiver sees the crop |
| Fuzzy test-name match | Suggestion only → review |
| Report sent as several photos / several reports in one PDF | Pages formed into reports by header; "same report?" when unsure |
| Resent report / amendment | Linked and already shown; amendments reviewed |
| Worker killed / zombie worker after lease expiry | Lease expires → resume; fenced writes reject the zombie |
| Gemini call hangs | 180 s timeout → failed attempt, retried with backoff (040; the spike hung 8 h without it) |
| Tilted / curled phone photo | Same-row check along the page tilt (±2° cap keeps next-row values failing); residual failures go to review (038) |
| Quota 429 (minute/day), 503, safety block, truncated JSON | Quota wait via run_after (gives up 72 h after the first) / "could not be read" with reason / page marked unreadable |
| Model renamed or withdrawn | Config; eval re-run before switching; cache keyed by model |
| Document that is not an approved source | Refused; never sent to Gemini; audited |
| Password-protected PDF, mojibake, rotated, hybrid, continuation page without a table header | Ask (as designed) / OCR fallback / rotate / OCR regions / review |
| Prompt injection in a document | Data-not-instructions, schema output, gates still apply |
| Layout drifts after being trusted | First correction or rejection of a real row revokes trust |
| Caregiver rubber-stamps | One-at-a-time review; limitation stated (caregiver error not measured) |
| Audit row tampered | `verify_chain` reports first broken link / anchor mismatch |

## 9. Evaluation

**Headline:** per slice, the **silent-error rate** — critical errors among auto-checked values — with its bound counted over reports and said in plain words, alongside critical errors among all **shown values** (auto-checked, and verified in a simulated-caregiver run), with **95% confidence intervals bootstrapped by document**, reported **next to the review rate** and the **auto-check share**. (Expected: photos → 0% auto-checked.) Zero errors in N values is reported as "upper bound ≈ 3/N", not as "0%". Range errors are counted separately.

**Slices:** **known layouts** (synthetic, development layouts); **new layouts** (synthetic, held-out — **temporal holdout**: the repo is tagged at "parser frozen", *then* held-out layouts are written, ideally from layout descriptions written by someone else); **real images** (real EkaCare lab reports, 30–50 labelled blind by a single AI labeller, said every time; labelled truth includes the printed collection date; **reported overall and by capture type (digital / photo)**, 041); and the **grouping check**. The model read runs on Flash-Lite; a 3.8 Flash comparison on a fixed 20-page sample is available behind `--flash-sample` (039).

**Secondary — fault injection:** errors planted at the **word layer** (OCR-style digit/decimal corruption) and into **both reads** (correlated shifts), as well as the model read alone; each fault is caught, escaped, had no effect, or not tested; reports the catch rate **and publishes every escaped fault**. If it is 100% on the first run, it is reported as a sanity check, not a result.

**Also:** model read accuracy (F1 with precision and recall); model/table read agreement on text pages; test-code survival on photo variants; latency and quota per page; run-to-run variance (a fixed 10-page subset read twice, uncached). **Dropped:** LLM-judge rubric scoring (weak, costs quota).

**Stated limitations:** synthetic PDFs have perfect text layers (real lab PDFs are messier); n = 3 held-out layouts; small single-labeller real slice; the simulated caregiver never errs.

**Output:** `make eval` → `eval/RESULTS.md`.

## 10. Build order
0. **Spike — done** ([findings](../spikes/2026-12-17-spike-findings.md)). Was: **(1–2 days, throwaway):** one synthetic PDF and one EkaCare image end to end through OCR → Gemini model read (word ids on a dense page) → grounding. Measure OCR quality (PaddleOCR vs RapidOCR), word-id reliability, and quota per page → quota budget table. Findings logged; design adjusted before step 1.
1. Dataset fetch + manifest + privacy-check field; generator + signed test code; job runner with fencing; upload intake; caregivers.
2. Pages/words → model read → grounding + re-ask → review UI → timeline; **stub patient picker; minimal doctor brief**; audit chain from the first state change.
3. Table read, normalisation, validators, routing, trace view.
4. Eval: slices, temporal holdout, CIs, fault injection.
5. Report grouping, resent reports/amendments, patient resolution, layout trust.
6. Resilience demos, demo mode.
7. WhatsApp adapter + simulator. 8. Stretch.

**Video:** follow **one value** from a WhatsApp photo to the doctor brief (review with crop → verify → brief); then a text-PDF value auto-checked with every gate shown; failure demos: misaligned value caught, resent report not shown twice, worker killed and resumed; eval headline with CIs and review rate; tradeoffs; what's broken.

## 11. Threat model, private data and scale (described, not built)
- **Threats:** wrong value reaching a doctor (gates, review, verified-only doctor brief); the same value shown twice (repeated files, resent reports); prompt injection (data-not-instructions, schema, gates); history tampering (hash chain + anchor, same-disk caveat); private data to a free API (source guard as an accident guard); caregiver fatigue (one-at-a-time; not measured).
- **For private family data:** retention-safe provider or local model behind `Extractor`; encryption at rest (family phones are stored in plain text today); consent records; replace the source guard with a policy check; a separate app database role; caregiver-error sampling.
- **At volume:** queue service; per-lab layout libraries; caregiver assignment; cost per verified value.

## 12. Builder's call
Schema details; UI styling; prompt wording; thresholds (tuned on dev only); the 15–20 tests and ~8 fictional layouts; k for layout trust (default 3).
