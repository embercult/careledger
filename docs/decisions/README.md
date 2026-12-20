# Decision log

_Wording updated to the glossary in [CONTEXT.md](../../CONTEXT.md) on 2026-12-18; the original wording is in Git history. Decision 070 records why._

Why CareLedger is built the way it is. Each entry: **context → options → decision → why → trade-off accepted → what would change my mind**. The last field maps directly to the video's *Tradeoffs* section ("what would change your mind").

New decisions get appended; superseded ones are marked, never deleted (the same rule as the app's audit log; the one exception, the log's own rename before anything was live, is decision 070).

| # | Decision | Status | Date |
|---|---|---|---|
| [001](#001-problem-choice) | Problem: parents' scattered medical reports | Accepted | 2026-12-17 |
| [002](#002-positioning-governed-caregiver-agent-not-a-record-locker) | Positioning: governed agent, not a record locker | Accepted | 2026-12-17 |
| [003](#003-stack-python-pipeline--nextjs-ui) | Stack: Python pipeline + Next.js UI | Backend holds; UI **superseded by 034** | 2026-12-17 |
| [004](#004-provenance-via-ocr-word-ids-not-llm-coordinates) | Provenance via OCR word ids, not LLM coordinates | Accepted | 2026-12-17 |
| [005](#005-ai-provider-gemini-free-tier-only) | AI provider: Gemini free tier only | Accepted (supersedes Claude, then local models) | 2026-12-17 |
| [006](#006-synthetic-data-only) | Synthetic data only | **Superseded by 021** | 2026-12-17 |
| [007](#007-second-read-a-deterministic-table-read-first) | Second read: a deterministic table read first | Accepted (images: no table read, 027) | 2026-12-17 |
| [008](#008-durable-workflows-with-dbos-on-postgres) | Durable workflows with DBOS on Postgres | **Superseded by 015** | 2026-12-17 |
| [009](#009-audit-log-hash-chained-no-values-inside) | Audit log: hash-chained, no values inside | Amended by 018 | 2026-12-17 |
| [010](#010-doctor-brief-uses-human-verified-values-only) | Doctor brief uses human-verified values only | Accepted (bulk confirm removed) | 2026-12-17 |
| [011](#011-medications-change-only-through-confirmed-diffs) | Medications change only through confirmed diffs | Accepted, moved to stretch (019) | 2026-12-17 |
| [012](#012-questions-answered-in-the-web-ui-whatsapp-is-intake-only) | Questions in web UI; WhatsApp is intake only | Accepted | 2026-12-17 |
| [013](#013-qa-is-retrieval--one-call-not-an-agent) | Q&A is retrieval + one call, not an agent | Accepted, moved to stretch (019) | 2026-12-17 |
| [014](#014-synthetic-reports-use-fictional-labs) | Synthetic reports use fictional labs | Accepted | 2026-12-17 |
| [015](#015-hand-built-postgres-job-runner-instead-of-dbos) | Hand-built Postgres job runner instead of DBOS | Accepted, amended by 029 (fencing) | 2026-12-17 |
| [016](#016-honest-eval-held-out-layouts--fault-injection) | Honest eval: held-out layouts + fault injection | **Superseded by 023** | 2026-12-17 |
| [017](#017-stricter-grounding-and-independent-second-read) | Stricter grounding; image-only second read; photos never auto-checked | Amended by 027, 030 | 2026-12-17 |
| [018](#018-signed-synthetic-token-and-hmacd-audit-values) | Signed synthetic token; HMAC'd audit values | Amended by 025 (per-document key), 033 (accident guard) | 2026-12-17 |
| [019](#019-scope-cut) | Scope cut | Accepted | 2026-12-17 |
| [020](#020-bounded-agency-framing) | "Bounded agency" framing | Accepted | 2026-12-17 |
| [021](#021-data-indian-synthetic--public-indian-datasets) | Data: Indian synthetic + public Indian datasets | Amended by 026 | 2026-12-17 |
| [022](#022-real-slice-scored-by-hand-labels-not-only-rubrics) | Real slice scored by hand labels, not only rubrics | Amended by 023 (judge dropped) | 2026-12-17 |
| [023](#023-headline-metric-critical-errors-among-shown-values-with-cis) | Headline metric: critical errors among shown values, with CIs | Accepted | 2026-12-17 |
| [024](#024-reports-can-span-documents-report_pages) | Reports can span documents (`report_pages`) | Accepted | 2026-12-17 |
| [025](#025-per-document-hmac-key-for-the-audit-log) | Per-document HMAC key for the audit log | Accepted | 2026-12-17 |
| [026](#026-only-hand-labelled-pii-checked-ekacare-images-go-to-gemini) | Only hand-labelled, PII-checked EkaCare images go to Gemini | Accepted | 2026-12-17 |
| [027](#027-ocr-on-cpu-engine-decided-by-spike-no-table-read-for-images) | OCR on CPU, engine decided by spike; no table read for images | Accepted; engine chosen in 036 | 2026-12-17 |
| [028](#028-ui-framework-and-pdf-library-reopened) | UI framework and PDF library reopened | Resolved by 034 | 2026-12-17 |
| [029](#029-spike-first-fenced-leases-revised-build-order) | Spike first; fenced leases; revised build order | Accepted | 2026-12-17 |
| [030](#030-grounding-details-token-normalisation-independent-rows-one-bounded-retry) | Token normalisation, independent rows, one bounded retry | Accepted, amended by 038 (tilt) | 2026-12-17 |
| [031](#031-layout-trust-k3-revocable) | Layout trust: k=3, revocable | Accepted | 2026-12-17 |
| [032](#032-scope-boundaries-made-explicit) | Scope boundaries made explicit | Accepted | 2026-12-17 |
| [033](#033-approved-source-guard-is-an-accident-guard) | Approved-source guard is an accident guard | Accepted | 2026-12-17 |
| [034](#034-ui-vite--react--ts-spa-pdf-pypdfium2--pdfplumber-mit-repo) | UI: Vite + React + TS SPA; PDF: pypdfium2 + pdfplumber; MIT repo | Accepted | 2026-12-17 |
| [035](#035-one-plan-per-build-step-spike-plan-first) | One plan per build step; spike plan first | Accepted | 2026-12-17 |
| [036](#036-ocr-engine-rapidocr) | OCR engine: RapidOCR | Accepted (resolves 027's open choice) | 2026-12-17 |
| [037](#037-word-id-provenance-confirmed-by-the-spike) | Word-id provenance confirmed by the spike | Accepted | 2026-12-17 |
| [038](#038-same-row-check-corrects-for-page-tilt) | Same-row check corrects for page tilt | **Superseded by 048** | 2026-12-17 |
| [039](#039-model-read-runs-on-flash-lite-38-flash-on-a-comparison-sample) | Model read runs on Flash-Lite; 3.8 Flash on a comparison sample | Accepted | 2026-12-17 |
| [040](#040-gemini-calls-time-out-503-is-normal-weather) | Gemini calls time out; 503 is normal weather | Accepted | 2026-12-17 |
| [041](#041-unit-text-from-cited-words-slice-c-split-by-capture-type) | Unit text from cited words; slice C split by capture type | Accepted | 2026-12-17 |
| [042](#042-embedded-postgres-pgserver-for-dev-and-tests) | Embedded Postgres (pgserver) for dev and tests | Accepted | 2026-12-17 |
| [043](#043-signed-qr-payload-format-and-libraries) | Signed QR: payload format and libraries | Accepted | 2026-12-17 |
| [044](#044-lab-test-table-from-nidaankosha-statistics) | Lab-test table from NidaanKosha statistics | Accepted | 2026-12-17 |
| [045](#045-rejected-uploads-keep-a-row-not-the-file) | Rejected uploads keep a row, not the file | Accepted | 2026-12-17 |
| [046](#046-workers-heartbeat-their-lease) | Workers heartbeat their lease | Accepted | 2026-12-17 |
| [047](#047-one-report-per-document-until-step-5) | One report per document until step 5 | Accepted | 2026-12-17 |
| [048](#048-photo-rows-compared-along-their-neighbours-slope) | Photo rows compared along their neighbours' slope | Accepted (supersedes 038's interim rule) | 2026-12-17 |
| [049](#049-every-value-goes-to-review-in-step-2) | Every value goes to review in step 2 | Accepted | 2026-12-17 |
| [050](#050-quota-waits-are-deferrals-not-attempts) | Quota waits are deferrals, not attempts | Accepted | 2026-12-17 |
| [051](#051-audit-log-append-only-by-trigger) | Audit log append-only by trigger | Accepted | 2026-12-17 |
| [052](#052-ui-tests-component-tests-plus-one-browser-run) | UI tests: component tests plus one browser run | Accepted | 2026-12-17 |
| [053](#053-fastapi-serves-the-built-ui-types-pinned-to-the-api) | FastAPI serves the built UI; types pinned to the API | Accepted | 2026-12-17 |
| [054](#054-layout-trust-pulled-into-step-3) | Layout trust pulled into step 3 | Accepted | 2026-12-17 |
| [055](#055-table-read-header-driven-and-independent-of-the-model-read) | Table read: header-driven and independent of the model read | Accepted | 2026-12-17 |
| [056](#056-loinc-verified-via-nlm-units-by-a-hand-written-table) | LOINC verified via NLM; units by a hand-written table | Accepted | 2026-12-17 |
| [057](#057-routing-re-runs-a-rejection-revokes-trust) | Routing re-runs; a rejection revokes trust | Accepted | 2026-12-17 |
| [058](#058-the-real-slice-is-labelled-by-an-ai-stated) | The real slice is labelled by an AI (stated) | Accepted | 2026-12-17 |
| [059](#059-the-simulated-caregiver) | The simulated caregiver | Accepted | 2026-12-18 |
| [060](#060-what-counts-as-a-critical-error) | What counts as a critical error | Accepted | 2026-12-18 |
| [061](#061-on-photos-the-models-unit-is-shown-and-the-ocrs-is-evidence) | On photos, a disputed unit is the person's choice | Accepted | 2026-12-18 |
| [062](#062-fault-injection-what-two-reads-of-the-same-words-cannot-catch) | Fault injection: what two reads of the same words cannot catch | Accepted | 2026-12-18 |
| [063](#063-the-patient-from-the-header-only-when-unique-and-printed) | The patient from the header, only when unique and printed | Accepted | 2026-12-18 |
| [064](#064-reports-are-formed-from-pages-by-header) | Reports are formed from pages by header | Accepted | 2026-12-18 |
| [065](#065-resent-reports-linked-only-on-an-exact-content-match) | Resent reports linked only on an exact content match | Accepted | 2026-12-18 |
| [066](#066-same-report-is-a-question-never-a-guess) | "Same report?" is a question, never a guess | Accepted | 2026-12-18 |
| [067](#067-demo-mode-replays-a-pack-keyed-by-page-content) | Demo mode replays a pack keyed by page content | Accepted | 2026-12-18 |
| [068](#068-docker-compose-written-then-run) | Docker Compose: written, then run | Accepted | 2026-12-18 |
| [069](#069-whatsapp-a-real-signed-webhook-a-simulated-meta) | WhatsApp: a real signed webhook, a simulated Meta | Accepted | 2026-12-18 |
| [070](#070-one-vocabulary-from-the-glossary-to-the-database) | One vocabulary, from the glossary to the database | Accepted | 2026-12-18 |
| [047](#047-one-report-per-document-until-step-5) | (047 superseded by 064) | Superseded | 2026-12-18 |

---

## 001 Problem choice
**Context.** The challenge asks for a real problem I've personally had that "needs a system, not just a script".
**Options.** Researched and scored: (a) forgetting where household items are stored; (b) skincare/supplement clashes; (c) finding nearby people for casual hobbies; (d) parents' medical reports scattered across WhatsApp, labs, hospitals and email. Also screened ~16 Indian-metro pain points (deposits, insurance deductions, AIS mismatches…).
**Decision.** (d).
**Why.** Lived pain with real stakes; needs a genuine system (multi-source intake, extraction, reconciliation, human review, audit); the closest match to Damco's own business (governed document intake for insurance); rich, honest failure modes. (b) is largely solved by SkinSort and borders on medical advice; (c) can't be demoed solo (two-sided marketplace); (a) was the runner-up — great demo, but a crowded field of photo-inventory apps and a weaker link to Damco.
**Trade-off accepted.** Health data brings privacy and liability weight → handled by synthetic data (006) and no-advice rules.
**What would change my mind.** If the build were judged mainly on consumer delight rather than system design, (a) would win.

## 002 Positioning: governed caregiver agent, not a record locker
**Context.** Eka Care already parses reports into trends; DRiefcase, Kept, MedNode already accept WhatsApp forwards.
**Decision.** Differentiate on *trust*: every value has provenance to the source pixels, uncertain values go to a human, every action is audited.
**Why.** That gap is unclaimed by competitors and is exactly what Damco sells.
**Trade-off accepted.** Fewer consumer features (no reminders, no diagnosis).
**What would change my mind.** A competitor already shipping per-value provenance + review queues.

## 003 Stack: Python pipeline + Next.js UI
**Options.** A: Python (FastAPI, DBOS, PyMuPDF, PaddleOCR) + Next.js. B: all TypeScript with cloud OCR. C: an autonomous LLM agent driving the pipeline.
**Decision.** A.
**Why.** OCR, unit-conversion and eval tooling are strongest in Python; OCR runs locally and free. B adds a second cloud provider and per-page cost. C lets a model decide what happens to health data, contradicting the governance promise.
**Trade-off accepted.** Two languages in one repo.
**What would change my mind.** A team that only knows TypeScript, or a good local OCR library for Node.

## 004 Provenance via OCR word ids, not LLM coordinates
**Context.** The review screen must show the exact spot on the report a value came from.
**Decision.** Get word boxes from the PDF text layer or PaddleOCR; the LLM returns *which word ids* it used; code checks the ids exist and their text matches the value.
**Why.** Research (17-engine OCR benchmark; developer reports on Gemini `box_2d`) shows vision-LLM coordinates are unreliable; classical OCR is accurate. Asking for ids turns grounding into a checkable classification task (Ironclad's grounding write-up). A value with no matching words is a likely hallucination.
**Trade-off accepted.** An extra OCR stage; OCR errors propagate.
**What would change my mind.** An LLM with measured word-level box accuracy close to OCR.

## 005 AI provider: Gemini free tier only
**History.** Claude Opus 5.5 (best quality, ~$0.05/page) → local models via Ollama on my RTX 4080 SUPER (free, private) → **Gemini API free tier**.
**Decision.** Gemini free tier is the only AI provider.
**Why.** Zero cost, one hosted provider, strong multimodal + JSON-schema output, no GPU setup for anyone cloning the repo.
**Trade-off accepted.** Free-tier terms allow Google to use prompts for product improvement and human review → forces synthetic-only data (006). Daily quotas and model churn → rate limiter, 429 back-off, response cache, model id as config.
**What would change my mind.** Needing real patient data → a paid provider with no-training terms, or local models behind the same `Extractor` interface.

## 006 Synthetic data only
**Decision.** The app processes only documents marked `is_synthetic`; intake rejects others and the Gemini client asserts again.
**Why.** Follows from 005's data terms, and keeps the public repo free of anyone's health data.
**Trade-off accepted.** Eval numbers measure synthetic difficulty, not real-world difficulty — stated openly in the video's "what's broken".
**What would change my mind.** A retention-safe provider (see 005).

## 007 Second read: a deterministic table read first
**Context.** Auto-checking needs an independent check of the model read.
**Options.** Second LLM (local or Gemini Lite) vs a rule-based table read over word geometry.
**Decision.** A deterministic table read for text-layer PDFs; a second, different Gemini model only for photos/scans or where the table read finds no table.
**Why.** A table read shares none of the LLM's failure modes and costs no quota; two LLMs fail in correlated ways.
**Trade-off accepted.** Parser needs per-layout robustness work.
**What would change my mind.** Eval showing the table read disagrees so often that everything lands in review.

## 008 Durable workflows with DBOS on Postgres
**Options.** Temporal, Inngest/Hatchet, Celery/RQ, Postgres queues (procrastinate), LangGraph interrupts, DBOS.
**Decision.** DBOS.
**Why.** Durable steps, retries and crash recovery with state in the Postgres we already run — no extra server. Lets the video show "kill the worker, it resumes".
**Trade-off accepted.** Younger ecosystem than Temporal; comparisons found were mostly vendor-written (noted).
**What would change my mind.** Multi-service scale or long human waits inside workflows → Temporal.

## 009 Audit log: hash-chained, no values inside
**Decision.** Append-only `audit_events` (DB trigger + revoked UPDATE/DELETE), each row hash-chained to the previous; rows hold ids, statuses and hashes of values — never the values.
**Why.** Tamper-evidence that can be demoed (`verify_chain`), and erasure stays complete because the permanent log holds no health data.
**Trade-off accepted.** Detects tampering, can't prevent a DB superuser; history readers need the `report_values` table for actual values.
**What would change my mind.** A regulatory need to keep values in the audit trail.

## 010 Doctor brief uses human-verified values only
**Context.** Auto-checked values were never verified by a person, which would make the core promise false.
**Decision.** Brief uses `verified` values only; a one-screen "confirm these" step before printing. Trends may show auto-checked values, visibly marked.
**Why.** Keeps "every number shown to a doctor was verified by a person" literally true.
**Trade-off accepted.** One more click before printing.
**Built in step 10 (decision 073).** The confirm step is built as a warning rather than a click: each test in the brief says when a newer value is not yet checked by a person, with a link to the review queue, and every value shows the lab's printed range and flag.

## 011 Medications change only through confirmed diffs
**Decision.** New prescriptions propose adds/changes; an omitted drug triggers "stopped?" rather than an assumption; discharge summaries propose line-by-line replacements. No third-party drug database.
**Why.** Inferring "stopped" from absence is unsafe; no licence-clean Indian brand→generic dataset exists.
**Trade-off accepted.** More caregiver effort; no interaction checks.

## 012 Questions answered in the web UI; WhatsApp is intake only
**Decision.** WhatsApp receives files and sends a one-line acknowledgement inside the free 24-hour window; all questions are answered in the web UI. Multiple family phones allowed via `family_phones`.
**Why.** Avoids a WhatsApp conversation state machine and Meta template approvals; keeps all decisions on a screen that can show source crops.
**Trade-off accepted.** Caregiver must open the web app to act.

## 013 Q&A is retrieval + one call, not an agent
**Decision.** Code retrieves verified values; one Gemini call answers with citations; citations checked against the retrieved set; no data → "no verified data" without calling the model.
**Why.** An agent choosing its own tools over health data is harder to govern and test; the question set is narrow.
**What would change my mind.** Questions that genuinely need multi-step exploration.

## 014 Synthetic reports use fictional labs
**Decision.** Synthetic reports reproduce *layout variations* of real Indian lab reports under fictional lab names, with no real names, logos or branding, and a "SYNTHETIC" watermark.
**Why.** A public repo must not contain documents that could pass as a real lab's records.
**Trade-off accepted.** Layouts are approximations of real ones.

---

*Entries 015–020 came out of the independent architecture review ([docs/reviews/2026-12-17-architecture-review.md](../reviews/2026-12-17-architecture-review.md)).*

## 015 Hand-built Postgres job runner instead of DBOS
**Supersedes 008.**
**Context.** Review: DBOS was scheduled late but shapes every step; retrofitting is a rewrite, and changing workflow code with runs in flight breaks recovery.
**Decision.** A small `steps` table worked with `SELECT … FOR UPDATE SKIP LOCKED`, leases, attempts, `run_after` for scheduled retries/quota waits, idempotent steps that pass references not payloads. Built from step 1.
**Why.** ~200 lines I can explain line by line on camera, no framework lock-in, and it shows I understand durability rather than that I can install it.
**Trade-off accepted.** I own the bugs (leases, retries); no built-in workflow UI → the document trace view fills that gap.
**What would change my mind.** Many step types, long-lived human waits inside workflows, or multiple services → DBOS or Temporal.

## 016 Honest eval: held-out layouts + fault injection
**Context.** Review: I write both the synthetic templates and the table read, so a plain accuracy number would grade itself.
**Decision.** 3 of ~8 layouts locked away and reported separately; thresholds tuned on a small dev set only; headline metric = **fault-injection catch rate** (how many deliberately corrupted values are still auto-checked); limitation said aloud.
**Why.** Measures the governance gates — the thing the product promises — without needing real data or quota.
**What would change my mind.** Access to a real, consented, labelled dataset.

## 017 Stricter grounding and independent second read
**Decision.** Numeric values must match a page token exactly; label/value/unit/range must sit on the same row. On scans and photos, the second read sees the image only (no OCR words). Photos and scans are never auto-checked. Fuzzy test-name matches are never auto-checked.
**Why.** The common real error is a value from the neighbouring row; and two reads over the same OCR output share OCR's mistakes.
**Trade-off accepted.** Higher review rate, especially for photos — reported honestly as auto-check rate vs critical error rate.

## 018 Signed synthetic token and HMAC'd audit values
**Amends 006 and 009.**
**Decision.** Every generated page carries a QR with an HMAC-signed token; intake and the Gemini client verify it. Audit rows store `HMAC(per-patient key, value)`; erasure destroys the key. Appends serialised by advisory lock; head hash anchored to a file.
**Why.** A self-asserted `is_synthetic` flag is honour-system; plain SHA-256 of a lab value like 7.2 is brute-forceable; concurrent appends fork a chain.

## 019 Scope cut
**Decision.** 15–20 tests (not 40); medications, Q&A and email intake become stretch; envelope encryption and consent management are described in a "real data" section rather than built; perceptual-hash dedupe dropped; generator and eval built first.
**Why.** Judged on understanding, not feature count; time goes to the parts that prove the core promise.

## 020 "Bounded agency" framing
**Decision.** Describe the system as bounded agency: the model only proposes; code decides trustworthiness; a human decides truth. Name where a freer agent would fit later (chasing missing reports, with approval on every outbound action).
**Why.** The design deliberately rejects a free-roaming agent, and Damco sells *governed* agents — saying exactly how much authority the model has is the point.

## 021 Data: Indian synthetic + public Indian datasets
**Supersedes 006; amends 018.**
**Context.** I clarified there is no hard synthetic-only rule: the requirement is *Indian* data, and publicly available datasets are fine. Private/family data stays out because of Gemini's free-tier terms.
**Options found** (researched Dec 2026): EkaCare validation set (288 real, PII-redacted Indian report images, MIT, click-through gated); EkaCare NidaanKosha-100k (100k anonymised Indian lab reports as readings, no images, CC BY-SA 4.0); Mendeley lab reports (Egyptian — rejected, not Indian); prescription datasets (cropped snippets, unreleased, or containing PII — rejected); lab websites' sample PDFs (copyrighted, branded — rejected).
**Decision.** Two approved sources: (1) synthetic reports whose test names, units, ranges and LOINC codes come from NidaanKosha; (2) the EkaCare image set, fetched by script, never committed. Guard: signed QR for synthetic, SHA-256 manifest for the public set.
**Why.** Real Indian vocabulary makes synthetic reports realistic; a real image slice breaks the "it only works on your own fake data" critique.
**Trade-off accepted.** The real slice is small and has no field-level labels; EkaCare images are real (redacted) documents, so they stay out of git and the video; derived tables from NidaanKosha are share-alike (CC BY-SA), kept in a separately licensed folder.
**What would change my mind.** A larger licensed Indian dataset with field-level ground truth.

## 022 Real slice scored by hand labels, not only rubrics
**Context.** EkaCare released true/false rubrics for an LLM judge, not the underlying field values.
**Decision.** Hand-label 30–50 lab reports from the image, before looking at model output, for exact field metrics; rubric pass-rate with a judge as a secondary, explicitly weaker signal (Gemini judging Gemini).
**Why.** Field-level numbers are comparable across all three eval slices; labelling blind avoids anchoring on the model's answer.
**Trade-off accepted.** A few hours of labelling; small sample → wide error bars, reported as such.


---

*Entries 023–033 came out of the second review, which challenged every earlier decision ([docs/reviews/2026-12-17-decision-challenge-review.md](../reviews/2026-12-17-decision-challenge-review.md)). Decisions it confirmed are listed there under "What held".*

## 023 Headline metric: critical errors among shown values, with CIs
**Supersedes 016's headline.**
**Context.** Reviewer: injecting faults into the model read only, on clean text PDFs, is caught ~100% by construction — a unit test dressed as an eval. And the path it measures is one real (image) intake never takes.
**Decision.** Headline per slice = critical-error rate among values shown to the user, with 95% CIs bootstrapped by document, beside the review rate and the share eligible to be auto-checked. Zero errors reported as "≤ 3/N". Fault injection becomes secondary, injected at the word layer and into both reads, with escapes published. Held-out layouts are a temporal holdout (tag repo, then author them). LLM-judge rubric scoring dropped.
**Why.** Measures what a doctor would actually see, with honest uncertainty, on every slice including real images.
**What would change my mind.** A large labelled real dataset, where plain field accuracy would be meaningful on its own.

## 024 Reports can span documents (`report_pages`)
**Context.** A two-page report often arrives as two WhatsApp photos; one PDF can hold several panels with different dates.
**Decision.** `report_pages` links a report to pages across documents; grouping by header with a "same report?" review question.
**Trade-off accepted.** One more pipeline step and review question type.
**What would change my mind.** Eval showing almost all inputs are single-document reports → simplify.

## 025 Per-document HMAC key for the audit log
**Supersedes the per-patient key in 018.**
**Why.** Audit events start before the patient is known (and patients can be reassigned), so a per-patient key often doesn't exist yet. A random key per document gives the same crypto-erasure with no ordering problem. Stated: the key lives in the same database, so it guards against leaks of the log, not against a database reader.

## 026 Only hand-labelled, PII-checked EkaCare images go to Gemini
**Amends 021.**
**Context.** Google's terms for unpaid Gemini say not to submit sensitive or personal information; the panel will ask why strangers' reports are acceptable when my parents' aren't.
**Decision.** Only the 30–50 images I hand-label are ever sent, each checked for residual personal details during labelling (recorded in the manifest). The rest of the 288 are never sent.
**Why.** They are publicly released, licensed (MIT) and redacted by the publisher; checking each one myself removes the remaining risk of leftover personal details. My parents' reports are unredacted and unpublished.
**What would change my mind.** Finding residual PII in the set → drop the real slice or switch to a no-training provider for it.

## 027 OCR on CPU, engine decided by spike; no table read for images
**Decision.** OCR runs on CPU inside Docker (GPU passthrough on Windows Docker is a time sink; the RTX 4080 goes unused — stated). PaddleOCR PP-OCRv5 vs RapidOCR decided by a spike on 10 EkaCare images. Images get no second read: they are never auto-checked, so a second Gemini call would spend quota without changing routing.
**What would change my mind.** OCR too slow on CPU for the eval → GPU on the host, outside Docker.

## 028 UI framework and PDF library reopened
**Context.** Reviewer: Next.js adds a container, API contract and auth plumbing for five screens; PyMuPDF is AGPL-3.0, which would make the public repo AGPL.
**Options.** UI: FastAPI + Jinja + HTMX (one language) vs a plain TypeScript SPA (no Next server features). PDF: pypdfium2 + pdfplumber (permissive; to verify) vs PyMuPDF (AGPL repo).
**Status.** Pending the author's choice.

## 029 Spike first; fenced leases; revised build order
**Decision.** Step 0 is a 1–2 day throwaway spike (one synthetic PDF and one EkaCare image end to end) to test three load-bearing assumptions: OCR on real photos, Gemini returning word ids reliably on dense pages, and quota per page (→ quota budget table). Job-runner writes are fenced by `lease_token` so a zombie worker can't commit. A stub patient picker and minimal doctor brief move into step 2.
**Why.** Five design revisions and zero code; the cheapest way to find out what's wrong is to run it.

## 030 Grounding details: token normalisation, independent rows, one bounded retry
**Decision.** A unit-tested token-normalisation table ("1,50,000", "13.5g/dL", "7.2%", "12.5 H", "<0.01"); the grounding gate and the table read each cluster rows themselves (no shared `row_id`); on grounding failure, one retry with the failure reasons fed back to the model, logged in the trace.
**Why.** Undefined tokenisation either fails constantly or gets quietly loosened; a shared row clustering would let one bug pass both checks; the retry is the one place the model gets to act on feedback — bounded agency shown, not just claimed.

## 031 Layout trust: k=3, revocable
**Decision.** A layout is trusted after 3 reports fully verified with zero corrections; any later human correction revokes trust.
**Why.** One report is too little evidence, and trust that can't be lost hides drift.

## 032 Scope boundaries made explicit
**Decision.** Lab reports only (EkaCare prescriptions filtered out); English-only; a single caregiver per item in the review queue, caregiver error not measured; two seeded local users so audit actors are real; blobs on the local filesystem; generated fixtures and `lab_tests.csv` under CC BY-SA 4.0 in `data/`; 15–20 tests hand-verified against LOINC because NidaanKosha's codes are themselves LLM-extracted; temperature 0 and schema version in the cache key.

## 033 Approved-source guard is an accident guard
**Decision.** Describe the signed QR + manifest as a guard against *accidentally* sending private data, not as security: the signing secret is in `.env`, and anyone who clones the repo can sign pages.
**Why.** Over-claiming security in a governance pitch is worse than an honest, narrower claim.

## 034 UI: Vite + React + TS SPA; PDF: pypdfium2 + pdfplumber; MIT repo
**Resolves 028; supersedes the Next.js part of 003.**
**Context.** I want to keep TypeScript for the UI. The UI is a local, logged-in, single-family tool: review screens with crop overlays and keyboard shortcuts, a timeline chart, a printable brief — all talking to the FastAPI backend.
**Options (UI).** Next.js; Vite + React SPA; SvelteKit (static); Vue/Nuxt; React Router v7 / Remix in SPA mode.
**Decision (UI).** Vite + React + TypeScript SPA, TanStack Router + Query, API types generated from FastAPI's OpenAPI schema.
**Why.** No SEO or server rendering needed, so Next.js's server features would only duplicate FastAPI and add a server process. A static SPA is one build artefact. Generating types from OpenAPI makes the Python–TypeScript boundary a typed, checked contract — the main risk of a two-language stack, turned into a talking point. React has the widest ecosystem for the pieces needed (overlays, charts, hotkeys). SvelteKit would be lighter but adds little here and is less familiar to most reviewers.
**Decision (PDF).** pypdfium2 + pdfplumber instead of PyMuPDF; code licensed MIT; fixtures CC BY-SA (032).
**Why.** PyMuPDF is AGPL-3.0, which would make the whole public repo AGPL; the permissive pair covers rendering and word boxes. (Licences re-verified in the spike.)
**Trade-off accepted.** Two PDF libraries instead of one; pdfplumber is slower than PyMuPDF (irrelevant at this volume).
**What would change my mind.** Needing server-rendered pages or public SEO → Next.js; pdfplumber failing on real lab PDFs in the spike → reconsider PyMuPDF and accept AGPL.

## 035 One plan per build step; spike plan first
**Context.** The approved design (rev 6) says the step 0 spike decides the OCR engine and the quota budget and may change the design.
**Decision.** Write an implementation plan for the spike only (`docs/superpowers/plans/2026-12-17-careledger-step0-spike.md`); each later build step gets its own plan after the spike findings.
**Why.** A detailed plan for steps 1–8 written now would encode guesses the spike exists to test.
**Trade-off accepted.** More planning rounds; no single end-to-end task list yet.

## 036 OCR engine: RapidOCR
**Context.** 027 left the OCR engine to the spike: PaddleOCR PP-OCRv5 vs RapidOCR (the same PP-OCR models on ONNX Runtime), CPU only.
**Options.** PaddleOCR 3.x; RapidOCR; a cloud OCR (ruled out: private data later, and no paid APIs).
**Decision.** RapidOCR.
**Why.** On 10 EkaCare images RapidOCR took 8–24 s per image with mean confidence 0.984–0.999, and read 17/17 checked tokens exactly (photo and digital). PaddleOCR took 350–678 s per image for similar confidence (token accuracy was not compared in the spike; a later check on eka_002 gave Paddle 4/6, because it splits words differently), crashed in oneDNN until `enable_mkldnn=False`, and needed a short venv path to import on Windows. Evidence: `spike/out/ocr_bakeoff*.md`.
**Trade-off accepted.** Less control over Paddle-only pipeline features (document unwarping, orientation models) we might want for bad photos.
**What would change my mind.** Slice C shows OCR misreads RapidOCR causes and Paddle doesn't; or we need unwarping for curled photos (see 038).

## 037 Word-id provenance confirmed by the spike
**Context.** 004 bet that Gemini can cite OCR word ids reliably, so no model coordinates are needed. The spike tested it on a 45-row, 414-word page and on real images.
**Decision.** Keep word-id provenance as designed; no table-region splitting needed at this density.
**Why.** Dense synthetic page: 45/45 rows, every cited value exact, every row correct, complete JSON, same row counts across two runs (only run 1's text was saved). Real photo: 14/14 cited values exact, and two different models (3.8 Flash, Flash-Lite) cited the *same word ids* for every row.
**Trade-off accepted.** Token cost grows with the word list (~5k input tokens for a dense page).
**What would change my mind.** Truncation (`MAX_TOKENS`) or wrong-id rates above a few percent on slice C, or pages much denser than 45 rows.

## 038 Same-row check corrects for page tilt
**Context.** On a phone photo (eka_002) every cited value was right, but 6/14 rows failed the same-row check: the photo is tilted ~1.4°, so the unit column sits ~70 px (half a row) above its label.
**Options.** Loosen the overlap threshold (rejected: lets next-row values through); per-page tilt estimate; per-line angles from OCR; deskew/dewarp the image before OCR.
**Decision.** For now, estimate one tilt per page (median label-to-far-column slope, capped at ±2°) and compare rows along it. In the product, prefer each OCR line's own angle (RapidOCR returns rotated boxes), which doesn't depend on the model's citations.
**Why.** The cap keeps a value cited from the next row (~150 px away) failing; tested both ways. Result: 12/14 rows pass, synthetic pages unchanged at 1.0. But the single angle (0.83°) fixed the 6 steep top rows and *broke* the 2 nearly level bottom rows, which had passed before. After the final review the estimate needs ≥ 3 rows, uses only value/unit words (ranges can span lines), and runs only on OCR'd photos.
**Trade-off accepted.** The per-page estimate uses the model's own citations (a wrong majority could bend it). The ±2° cap is an angle, not a fraction of the row pitch, so on dense layouts it bounds less than it seems. Photos whose tilt varies down the page (perspective, curl) still send some correct rows to review — the safe direction.
**What would change my mind.** Slice C review rate dominated by same-row failures on correct values → per-line angles or dewarping becomes a step-2 task.

## 039 Model read runs on Flash-Lite; 3.8 Flash on a comparison sample
**Context.** The design rule: if one full eval needs more than ~1 day of free quota, shrink it. A full eval is ~240 calls (140 pages, retries, 503 overhead). gemini-3.8-flash allows 20 requests/day (confirmed in AI Studio on 2026-12-19; Flash-Lite: 500/day, 15 per minute) → ~12 days per eval.
**Options.** Shrink the eval to ~20 pages; spread one eval over two weeks; use gemini-3.5-flash-lite (~500/day); pay (ruled out, 005).
**Decision.** Flash-Lite runs the model read for the pipeline and the eval. 3.8 Flash runs on a fixed 20-page comparison sample (one day's quota), reported next to Lite.
**Why.** On the 4 pages both models read, Lite matched 3.8 Flash on rows, recall on synthetic truth and cited value word ids (labels and units differed as described in 041). It also read a page Flash couldn't reach (503s). It was 3–22× faster per page (3–13 s vs 20–127 s). One full eval ≈ 0.5 day of Lite quota, so the eval keeps its size.
**Trade-off accepted.** Four comparable pages is a small comparison; Lite emits 48–120% more output tokens; Lite "corrects" OCR misreads in units from the image (handled by 041).
**What would change my mind.** The 20-page comparison shows Flash grounding materially more rows than Lite, or AI Studio shows Lite's daily limit below ~200.

**Amended 2026-12-19 (decision 076's comparison).** The 3.8 Flash sample never ran: its 20 requests a day were spent on 503s two days running. Instead the same 24 pages (10 known-layout, 6 new-layout, 8 real) went through every free model that could read an image (`eval/MODELS.md`). Only Flash-Lite finished. Gemma 4 31B on the Gemini key (14,400 a day) answered "high demand" to 13 of its first 16 calls and read 3 pages in 40 minutes; NVIDIA NIM's two vision models refused every image ("content safety screening is temporarily unavailable"); OpenRouter's four free vision models were either rate-limited upstream or the same NIM models; Mistral's free plan refused the key (402). So Flash-Lite stays, now for a plainer reason: it is the only free model that reliably answers. That is a weaker claim than "it read best", and it is stated as such. *What would change my mind* gains one line: any free model finishing the 24 pages with fewer silent errors or a higher F1 on real images.

## 040 Gemini calls time out; 503 is normal weather
**Context.** One model-read call never returned and the spike run hung for 8 hours (the SDK sets no request timeout by default). 3.8 Flash had one outage window in which all 4 tries of one page got 503 "high demand", plus an earlier 503 that crashed the first run. The final review then found that the first timeout fix caught `httpx` timeouts while the SDK raises `httpx2` ones; both are caught now. The timeout firing was tested against a silent socket; the retry has not yet happened against the live API.
**Decision.** Every Gemini call has a 180 s request timeout. Timeouts and 503s are retried after 30 / 90 / 180 s, then the step is rescheduled through `run_after` with the reason recorded. The client never falls back to another model on its own: that would silently change what the eval measures.
**Why.** Dense pages took up to ~130 s on 3.8 Flash, so 180 s leaves headroom; anything longer is almost certainly stuck.
**Trade-off accepted.** A genuinely slow page is recorded as a failure and retried later.
**What would change my mind.** Legitimate calls regularly exceeding 180 s.
**Corrected in step 10 (decision 075).** The client never had the in-client 30 / 90 / 180 s retries described above. A timeout or 503 fails the attempt, and the runner retries it with its own backoff (10 s, 30 s, 2 min, 10 min; 5 attempts). A refused key or model (400, 401, 403, 404, or no key) now gives up at once.

## 041 Unit text from cited words; slice C split by capture type
**Context.** Where OCR misread a unit ("gm/md" for "gm/dl"), 3.8 Flash copied the OCR word and Flash-Lite wrote what the image shows. The model's unit string can't be trusted just because a word id was cited. Separately, EkaCare mixes digital renders and phone photos, which ground differently.
**Decision.** The stored unit and label text come from the cited words; when the model's string disagrees with the cited word, the row goes to review with both shown. Slice C results are reported overall and by capture type (digital / photo), with counts.
**Why.** Provenance means "the evidence is the page", not "the model said so". A digital/photo split shows where review load comes from.
**Trade-off accepted.** More rows go to review on photos; small sub-slices, so wide intervals.
**What would change my mind.** If unit disagreements turn out to be almost always the model being right, add a unit-correction suggestion in review (still verified by a caregiver).

## 042 Embedded Postgres (pgserver) for dev and tests
**Context.** Step 1 needs Postgres 16 (SKIP LOCKED, advisory locks). Docker Desktop is installed on the dev machine but its engine would not start without the author.
**Options.** Wait for Docker; install Postgres system-wide; SQLite for tests (no SKIP LOCKED — would test a different database); `pgserver`, a pip package bundling Postgres 16 binaries.
**Decision.** `pgserver` for development (`python -m careledger.devdb`, `DATABASE_URL=devdb`) and tests. Docker Compose remains the runtime target (step 6).
**Why.** Real Postgres 16.2 semantics with no system install and no admin rights. Creating a database takes ~2 s on its Windows build, so tests share one migrated database and truncate it per test (suite 3 min → under 1 min).
**Trade-off accepted.** Dev differs from the eventual Docker image (same major version); pgserver is a small project (Apache-2.0).
**What would change my mind.** A behaviour difference against Docker's postgres:16 image, or pgserver breaking on a Windows update.

## 043 Signed QR: payload format and libraries
**Decision.** Every synthetic page carries `CLSYN1|<report_id>|<page_no>|<sig>`, sig = 128-bit truncated HMAC-SHA256 over report id and page. Generated with `qrcode` (BSD), decoded with `zxing-cpp` (Apache-2.0). A PDF passes only if *every* page carries a valid code; an image only if its code is valid. Reasons are explicit (`qr_missing`, `qr_bad_signature`, `qr_unreadable`); nothing is approved by fallback.
**Why.** Per-page signatures let a photo of one page be recognised on its own. zxing-cpp read the code from a page shrunk to 75% and tilted 4°; at 15% it refuses, as it should.
**Trade-off accepted.** Accident guard only (033): anyone with the repo's `.env` can sign; a copied QR on another page passes; pages of two synthetic reports merged into one PDF pass as one document.
**What would change my mind.** Real phone photos of printed synthetic pages failing to decode often (QR survival is measured in the eval, design §9).

## 044 Lab-test table from NidaanKosha statistics
**Decision.** `data/lab_tests.csv` (18 tests) takes names, units and value spread from NidaanKosha-100k's 6.8 M rows (5th–95th percentile, widened); reference ranges are typical printed adult ranges from Indian labs; LOINC codes are copied but marked `loinc_verified=false` until the step 3 hand check.
**Why.** Generated reports look like Indian reports (lakhs/cumm platelets, Indian digit grouping, common printed names), from data rather than guesses.
**Trade-off accepted.** One adult range per test (sex-specific ranges simplified); synthetic flags may differ from a real lab's for one sex.
**What would change my mind.** The step 3 LOINC check finding NidaanKosha's codes wrong for several of the 18.

## 045 Rejected uploads keep a row, not the file
**Decision.** A file the source guard rejects gets a `documents` row (`status='rejected'`, reason, hash, uploader) but its bytes are never stored and no step is queued. Empty, oversized (> 20 MB) or non-PDF/PNG/JPEG files are refused before anything is written.
**Why.** "Rejected; never sent to Gemini; audited" (design §8) needs a trail; keeping the file would keep exactly the data the guard exists to keep out.
**What would change my mind.** A need to re-check rejected files after a guard change (the uploader re-sends instead).

## 046 Workers heartbeat their lease
**Context.** Gemini calls take up to ~130 s (spike); a fixed lease shorter than that would let a second worker take over a step that is still running.
**Decision.** While a handler runs, the worker extends its lease every third of the lease period (fenced on its token). If the worker dies, heartbeats stop and the lease expires.
**Why.** Leases stay short (fast recovery after a crash) without cutting off long steps. Tested both ways: a 3 s step under a 1 s lease is not taken over; a killed worker's step is resumed by another worker as attempt 2.
**What would change my mind.** A hung handler (alive but stuck) holding a step forever: that needs a per-step timeout, planned with the Gemini client in step 2.
**Still open after step 10.** The model call has its 180 s timeout. OCR and PDF rendering have none, so a handler stuck there would hold its step until a person stops the worker. This is an accepted risk.

## 047 One report per document until step 5
**Decision.** In step 2 each document becomes exactly one report (unique index on `reports.document_id`), and a person chooses its patient from the two seeded patients.
**Why.** Grouping pages across documents and resolving patients from headers are step 5; building them now would be built twice. The data model (`report_pages`) already allows a report to span documents.
**What would change my mind.** Nothing; step 5 drops the unique index.

## 048 Photo rows compared along their neighbours' slope
**Context.** The spike's page-wide tilt (038) broke level rows on a curled photo. The step 2a plan replaced it with "each OCR line's own angle", but on eka_002 RapidOCR's boxes reported 0° for rows that rise ~1.1°, so that rule grounded only 11/14 correct rows.
**Decision.** For photo pages, each row is compared along a straight-line fit of its 4 nearest rows' label-to-value/unit slopes, **leaving the row itself out**; the OCR line angle is only a fallback for pages with fewer than three rows. Text-layer pages compare flat.
**Why.** On eka_002 (both models' answers): 14/14 correct rows grounded (spike: 12/14); with every value cited from the row below or the row above, 0/13 grounded. A wrong citation cannot justify its own slope.
**Amended after the step 2a review.** The reviewer showed that when *every* row cites the next row's value, the neighbours agree on a bent slope (42/44 wrongly grounded on a dense 27 px-pitch photo). Two limits now come from OCR geometry alone, never from citations, with the pitch measured in the cited value's own column: (1) the slope may move a cited word by less than half a row; (2) after correction each cited word must lie within a quarter of a row of the label's line. Beyond that, "tilted page" and "value from the next row" look the same, so the row goes to a person. Result: every shifted-by-one table in the test set grounds 0 rows; eka_002 still grounds 14/14 correct rows and 0/13 next-row, previous-row or fully shifted citations.
**Trade-off accepted.** Correct rows on dense, noticeably tilted photos may now go to review (safe direction). The slope still comes from neighbours' citations, within those limits.
**What would change my mind.** Slice C photos where neighbours disagree (e.g. two-column layouts); then per-column fits or image dewarping.

## 049 Every value goes to review in step 2
**Decision.** All extracted values are `needs_review`, grounded or not; ungrounded ones are marked `ungrounded` with reason codes.
**Why.** Auto-checking needs every gate (table read, normalisation, layout trust — design §7), which arrive in step 3. Routing everything to a human is the safe default until then.

## 050 Quota waits are deferrals, not attempts
**Decision.** A 429 defers the step to Google's retry delay (per minute) or past midnight Pacific (per day) without spending one of its attempts (`steps.deferrals` counts them). 503s and timeouts go through the normal backoff and do spend attempts.
**Why.** On the free tier a quota wait is expected, not a failure; spending attempts on it would dead-letter healthy documents after a busy day.
**What would change my mind.** A step deferred over and over (deferrals keep rising) — then cap deferrals and surface it in the Inbox.

## 051 Audit log append-only by trigger
**Decision.** `audit_events` refuses UPDATE, DELETE and TRUNCATE by trigger, plus the hash chain and an anchor file written after each commit. A separate database role without those privileges is described, not built.
**Why.** One app role on a local database: the trigger stops accidents and app bugs; the chain and anchor make anything else (a superuser) detectable. Tamper-evident, not tamper-proof (design §7).
**What would change my mind.** A hosted deployment: then a restricted app role and an off-machine anchor.

## 052 UI tests: component tests plus one browser run
**Decision.** Each screen is tested with Vitest + Testing Library against a small fetch mock (24 tests: keyboard actions, 409 handling, labels for unreviewed values, plain-language rejections). One end-to-end test drives a real browser (Playwright) through the built UI, the real API, database and pipeline (Gemini replaced by a ground-truth stand-in): upload, review every value, choose the patient, timeline, brief, audit chain.
**Why.** Component tests are fast and pin behaviour; the single browser run proves the pieces fit (it caught nothing new, and it exercises the multipart upload and SVG overlay the mocks cannot).
**Trade-off accepted.** Visual layout is checked by screenshots, not assertions.

## 053 FastAPI serves the built UI; types pinned to the API
**Decision.** In the demo and in end-to-end tests FastAPI serves `ui/dist` with an SPA fallback (same origin, so the session cookie needs no CORS). The UI's TypeScript types are generated from the committed `openapi.json`, and a pytest fails when that file drifts from the app.
**Why.** One server to run for the demo; a backend change that breaks the UI fails the build instead of the screen. TypeScript is pinned to 5.x because the type generator needs its compiler API.
**Known limit until step 3.** The timeline and brief group values by the test name as printed, so the same test printed under two names appears twice; step 3's normalisation (LOINC) merges them.

## 054 Layout trust pulled into step 3
**Context.** Auto-checking needs every gate, including "layout trusted", but the build order put layout trust in step 5, so step 3's routing could never auto-check anything.
**Decision.** Build revocable layout trust (k = 3, decision 031) in step 3. A layout fingerprint is the lab name, the table header words and the column bands (2 % of page width), from the table read's header detection.
**Why.** The demo's "a text-PDF value auto-accepted with every gate shown" needs it, and it is small.
**Finding.** The generator's HTML table sized its columns to content, so every report of one template had a different fingerprint; real lab templates have fixed columns, and the generator now does too.

## 055 Table read: header-driven and independent of the model read
**Decision.** The table read clusters text-layer words into lines itself, takes column bands from the table header, and never imports grounding, the model read or the LLM client (checked by an AST test). Without a header it returns no rows, so the gate fails and the value goes to review.
**Why.** Two reads that share code can share a bug; agreement only counts if they are independent (decision 030). On generated reports of both layouts it reproduces every row exactly.
**What would change my mind.** Real text-layer lab PDFs without a header row — then an x-gap column finder.

## 056 LOINC verified via NLM; units by a hand-written table
**Decision.** The 18 LOINC codes were checked against the LOINC table published by the US National Library of Medicine (Clinical Tables API); loinc.org refuses automated fetches. All names match; the API gives no status, so "active" is unconfirmed (recorded). Units convert only through `data/units.csv`; an unknown unit fails the gate rather than being guessed. Labels map by exact alias only; fuzzy matches are suggestions.
**What would change my mind.** A code found deprecated in the LOINC release — replace it before step 4's eval.

## 057 Routing re-runs; a rejection revokes trust
**Decision.** Routing runs after extract and again when a patient is chosen or a layout becomes trusted; it never touches verified, rejected or replaced values and is idempotent. Any correction *or rejection* on a layout revokes its trust and sends every value it auto-checked back to review. A `dates_valid` gate joins the design's list (validators include dates).
**Why.** Trust must be lost as easily as it is earned; a rejected row is an extraction error on that layout too.
**Trade-off accepted.** Trust is lost more often (the safe direction).
**Amended in step 10 (decision 073).** A rejection as a duplicate row (the same result printed again, e.g. in S.I. units) does not revoke trust: the row is real and was read right. The report still does not count as clean. Rejections take reason codes only.

## 058 The real slice is labelled by an AI (stated)
**Context.** Design §9 asks for 30–50 real EkaCare reports "hand-labelled blind (single labeller)". The author decided (2026-12-17): "You label it."
**Decision.** Claude labels slice C. The labeller is a separate agent with a fresh context that sees only the images and the label schema, never the pipeline's output (blind); it also records the residual-PII check for each image. RESULTS.md, the README and the video say "labels by an AI (Claude), not a person".
**Trade-off accepted.** An AI grading an AI pipeline is weaker evidence than a person's labels: shared blind spots (e.g. both misreading the same blurred digit) would hide errors. Mitigations: a different model family from the extractor (Claude vs Gemini), blind labelling, and every label file committed so anyone can audit it.
**What would change my mind.** If a spot check by the author finds label errors, slice C is relabelled by a person before the video.

## 059 The simulated caregiver
**Decision.** The eval's simulated caregiver acts only on what the review queue shows. It chooses the true patient first. For each shown value it finds the ground-truth row: by test (preferring the row with the same value, since a page can print glucose in mg/dl and mmol/l), else by label, else by a unique value. It then verifies the value, corrects the value and/or unit to what the page prints, or rejects it as "not a test result", and closes unreadable pages. It never touches auto-checked values: those are what the eval measures.
**Duplicates.** A second value that stands for a row another value already claimed is rejected as "Duplicate row". Examples: a test printed again in S.I. units, or an older column of a cumulative table; the slice C labels record one line per test. The fallback "the only row with this value" requires a similar test name (difflib ratio ≥ 0.6), so a right number under the wrong name is rejected, not verified. Auto-checked values are judged as routed, even if a later revocation sends them back to the caregiver.
**Units compare** ignoring case, spacing and glyph variants (μ/µ, ³). "mmol/l" vs a printed "mEq/l" counts as different, as does "IU/I" vs "IU/l" (a misread letter).
**Trade-off accepted.** A real caregiver makes mistakes and gets tired; this one never does. So shown-error rates for reviewed values are a floor, stated in RESULTS.md. The auto-checked numbers do not depend on it.
**Finding.** The first full run's simulated caregiver only checked values, never units. It "verified" 40 values whose shown unit was OCR noise (decision 061). The eval caught it as 48 critical errors on slice C; the harness was fixed and rerun.

## 060 What counts as a critical error
**Decision.** A critical error is a value a user would see (auto-checked or human-verified) whose value, unit or test differs from the page, or that is not a row on the page at all. Rates are per shown value; intervals resample whole documents (values on one report fail together). Zero errors are reported as "≤ 3/N" (rule of three), never as 0 %. Recall counts each truth row once, however many times it was extracted (a duplicate is an extra, not a hit; the first run showed 103 % recall).
**Why.** The promise is "every number shown to a doctor is right and traceable"; an error that review catches before anyone sees it costs caregiver time, not safety, and is reported as review load instead.
**Amended in step 10 (decision 071).** A wrong patient or collection date is also a critical error. Range and flag errors are counted apart as range errors. The headline is the silent-error number (critical errors among auto-checked values), with its bound counted over reports.

## 061 On photos, the model's unit is shown and the OCR's is evidence
**Context.** On real lab images, RapidOCR read units badly ("g/dL" → "7p/6", "mg/dL" → "m9/dlL") while Gemini read them right (40 of 40 disagreements on slice C). The app preferred the page's text for the shown unit. On text PDFs that is right, but on images it meant a verified value could reach a doctor as "14.2 7p/6".
**Decision.** On OCR pages, when the model's unit disagrees with the OCR text, the shown unit is the model's. The OCR text is kept in the gate's evidence ("the page text (OCR) reads '7p/6'"). The value still always goes to review (image page, unit gate failed), and the caregiver confirms it against the highlighted crop. On text-layer pages the page's own text still wins. Text glued after a number counts as a unit only if the model also read one, so '11.3*' and 'POSITIVE' no longer show '*' or 'POSITIVE' as their unit.
**Amended after the independent review.** If OCR is right and the model wrong, Enter would have verified the model's unit. So when the two disagree on a photo, Enter does nothing: the caregiver must press "Unit is 'g/dL' (model)" or "Unit is '…' (page text)", or edit.
**Trade-off accepted.** One extra click on disputed photo units. The evidence for "the model reads units better" is 40 of 40 disagreements on one dataset, so neither reading is made the default.

## 062 Fault injection: what two reads of the same words cannot catch
**Context.** The first fault run reported 20 of 20 caught. The independent review found the harness had corrected the first caught fault, which (rightly) revoked the layout's trust. So faults 2–20 ran on an untrusted layout, where everything goes to review anyway. Only 1 of 20 was a real test.
**Decision.** Each fault now runs on a trusted layout (fault reports are not reviewed inside the harness). A fault that arrives while the layout is untrusted is reported as "not tested". Value words are located on their label's row, so a range bound that prints the same number is never edited by mistake.
**Finding.** Rerun with trust held:
- Every fault in the model read alone is caught (grounding and the table read both fail).
- 4 of 15 faults in the stored words escape, e.g. uric acid 5.6 → 5.7, haemoglobin 12.0 → 12.2. Both reads see the same corrupted text, and the corrupted value stays plausible and inside the printed range.
- This is the designed limit: the table read checks the model read, not the page's pixels.
**What would change it.** A third read from the pixels for text-layer values that are about to be auto-checked (render the page and OCR the value's box). A text layer that disagrees with its own rendering then goes to review. Noted for a later step. Until then RESULTS.md publishes every escape.
**Built in step 10 (decision 073).** The third read now exists as the gate `pixels_agree`. Extract OCRs every text page once and compares the pixels under each value's cited words with the value. The fault class above (text layer corrupted, pixels right) goes to review. The fault harness edits only the stored words, so it now measures this gate. A fault in a page's pixels and its text alike would still pass, and so would any fault on a photo, which never auto-checks.

## 063 The patient from the header, only when unique and printed
**Context.** Step 2 asked a person "whose report is this?" for every report (decision 047). Most Indian lab reports print the patient's name.
**Decision.** The group step assigns the patient automatically only when three things all hold:
- The name the model read found in the header normalises to exactly one patient's name variant (case, adult titles such as Mr/Mrs/Smt/Shri, punctuation). "Master" and "Baby" mark a child and are kept, so they never match.
- The page prints exactly that name as the whole patient field: the words right after a "Patient Name" / "Patient" / "Name" label, up to the next label. So a referrer ("Ref. By: Dr. …", "Doctor Name: …"), a "B/O" (baby of) prefix or a longer name never matches.
- No other patient matches.

Otherwise the question stays, with the reason shown. The assignment is audited as `worker:group`, and a person can override it. Changing the patient later sends decided values back to review, and undoes resent-report and amendment links made under the old patient.
**Why.** A wrong patient is a critical error (a value in the wrong person's history); a missing one only costs a click.
**Measured.** Two places:
- The grouping check in RESULTS.md counts wrong assignments, which must be 0. It uses a ground-truth stand-in for the model read, which never misreads a name.
- The main eval slices now count every value shown under the wrong patient as a critical error.

**Amended after the independent review.** The first version accepted any line containing "Name" (a two-column "Patient Name: … Ref. By: Dr. Ramesh Kumar" line matched "Ramesh Kumar") and stripped "Master". Both are fixed, with tests.

## 064 Reports are formed from pages by header
**Decision.** Supersedes 047. The model read already returns each page's header (lab, dates, patient name), and extract stores it on the page. A new report starts where the header changes; a page with no header continues the report before it. Grouping runs at the start of the `route` step, in the same fenced transaction, not as a step of its own. Routing uses a report's own pages.
**Trade-off accepted.** A PDF holding two reports with identical headers (same lab, date and patient) stays one report. Their values still go to review on their own merits, and the two-report case it misses is rare.

## 065 Resent reports linked only on an exact content match
**Decision.** Nothing is linked or hidden unless the lab, the collection date and the patient are all known. The patient is the chosen one, or failing that a name read from the header. Without all three, two patients' same-day reports from one lab could be taken for each other. A report is a resent report only when every (test, value) pair, compared as a multiset, equals an earlier report's live values. Its values become `resent`: linked to the original, audited, and not shown twice. The same lab, date and patient with some values changed is an amendment: its unchanged values are linked and not shown twice (already shown), and its changed values fail `grouping_certain` with "changed from X in the report of …". Verifying an amended value replaces the old one.
A test printed more than once on a report (glucose fasting and PP both "Glucose", % and absolute counts) is never matched by name. It is not linked and not retired, and routing holds it for review. The link is undone, and the hidden values return to review, when the patient of either report changes or when the original value is rejected. Resent reports and amendments do not count towards layout trust.
**Why.** Linking on less than an exact match could hide a real change.
**Amended after the independent review.** The first version linked reports whose patient was unknown, collapsed repeated tests into one, and never revisited a link. All of these are fixed, with tests. The design accepts that a re-photo with one OCR difference looks like an amendment, which is safe because it goes to review.
**Clarified in step 10 (decision 072).** "Routing holds it for review" applies to a test printed more than once on an amendment. On any other report the table read reads only the result column, so an older cumulative column already fails `table_read_agrees`. The review card now says when a test is printed more than once on the page.

## 066 "Same report?" is a question, never a guess
**Decision.** A new report is asked about when an earlier report from another file has the same lab, collection date and patient, arrived within 72 h, and shares no test with it (one report sent as two photos). The answer is a person's. "Yes" moves the pages and values into the earlier report and sends decided values back to review. "No" keeps both. While the question is open, its values fail `grouping_certain`.
**Trade-off accepted.** Two genuinely separate same-day reports from one lab (e.g. a lipid panel and a thyroid panel) are asked about: one extra click, never a wrong merge.

## 067 Demo mode replays a pack keyed by page content
**Context.** The design asks for a demo mode that "replays from a warmed cache". The Gemini cache key includes the document id (decision 040), so a warmed cache cannot replay into a fresh database. The free tier also runs out or goes busy (it did, twice, during step 4 and 5 eval runs).
**Decision.** A separate pack, `demo/pack.jsonl`, holds recorded model-read answers keyed by page number, page-image hash, prompt hash, model and schema version, never by document id. It covers only the nine committed synthetic demo PDFs, which are committed because the keys hash their rendered pages. `ReplayClient` keeps the live client's rules: the approved-source re-check, and every call logged. A miss dead-letters the step with "not in the demo pack" and never calls Gemini. The resilience demos (`kill-worker`, `quota`, `misaligned`, `resent`) take the model read from the generator's ground truth, and say so. Each runs the real runner, gates and database and prints a short true story. The quota error and the misread are simulated; the kill is a real process kill.
**Trade-off accepted.** The video's replayed answers are from one recording, not a live call. That is stated on screen.
**Amended after the independent review.** The first version had several problems:
- The demo PDFs passed the source check only with the author's `QR_SECRET`; they are now approved by exact bytes (`demo/files.sha256`).
- A missing pack crashed the step; it is now a clean "demo pack not recorded" miss.
- `record` could leave a partial pack; it now writes it all or nothing.
- Unreadable answers were not recorded; they now replay as unreadable, so the bounded retry behaves as it did live.
- The demos shared the dev database's queue; demo documents are now worked only by the demo that sent them, and the kill-worker child works its own document with no key.
- The kill read the lease before the kill (a race); it now kills the real worker process (not the venv launcher) and tries the stale token while the new worker holds the step.

**Status.** The pack is not recorded yet; the README says so.

## 068 Docker Compose: written, then run
**Decision.** `compose.yaml` runs `postgres:16`, a one-shot `migrate`, `api` and `worker` from one multi-stage image. The first stage builds the UI; the second is Python with uv, with the OCR models baked in. Secrets come from `.env` and never enter the image, which `.dockerignore` and a test pin.
**Status.** Run on 2026-12-18, after the engine started: the image builds, the four services start, the UI is served, the API refuses requests without a login, and a synthetic report went through pages, words, the model read (one live Gemini call) and routing to 8 values in the review queue, on a database migrated to 0008. The first run found the image lacked `httpx` (a dev-only dependency), now a declared runtime dependency pinned by a test.
**What would change it.** A failure on another machine or a Linux host; so far it has run on one Windows machine with Docker Desktop.

## 069 WhatsApp: a real signed webhook, a simulated Meta
**Context.** Families share reports on WhatsApp; the design asks for "a signed webhook, ack 200, enqueue; a simulator for tests", with live Meta wiring as a stretch goal. Decision 012 keeps WhatsApp intake-only: a one-line acknowledgement, and several family phones.
**Decision.** The webhook is built as Meta specifies:
- GET answers the verification challenge.
- POST accepts only bodies whose `X-Hub-Signature-256` is the HMAC-SHA256 of the raw body under the app secret. It records each image or document from a family phone in `whatsapp_inbox`, unique on Meta's message id, so Meta's retries are no-ops, and returns 200 at once.

A stranger's message is recorded as ignored and gets no reply; its number and message id are kept, its content is not. Bodies over 1 MB are refused before being read. The worker drains the inbox when idle. It claims a file before the slow part, so a second worker leaves it alone; a claim older than 10 minutes is taken over, and if the first worker was only slow, the unique message id makes the second intake fail and be counted as an attempt rather than create a second document. Download or intake failures wait 30 s, then 60 s, and after three attempts the family phone is told. It runs the file through the same intake as a web upload (same source guard, same duplicate check) and records a one-line reply. A crash after intake cannot make a second document. A failed download is retried three times, then reported to the family phone. The Inbox shows "WhatsApp · Mum", the family phone's label, never the number.
**Not built.** Media download from the Graph API, sending replies through it, and a real Meta app. These are the `MediaSource` and `Messenger` interfaces, and both have simulator implementations only. The simulator stores media and signs webhooks as Meta documents it, so the webhook's and the worker's own code is what the tests exercise. Meta has never called the webhook.
**What live use needs.** A Meta developer app and a public URL (a tunnel), plus the two missing pieces: a Graph API `MediaSource` and a Graph API `Messenger`.
**Known limits (from the independent review).**
- The inbox drains only when no pipeline step is ready, so under sustained load files wait (real media ids expire).
- Phone numbers are stored in plain text in `documents.family_phone`, `whatsapp_inbox` and `whatsapp_outbox`, with no retention rule yet.
- A stale-claim takeover of a slow but live worker logs an error before the unique index settles it.

## 070 One vocabulary, from the glossary to the database
**Context.** Seven steps had grown several names for each idea:
- the extracted number was a `fact` in code, a "value" in the UI and a "result" in places;
- the person a report is about was a `patient` in code and a "parent" in the UI;
- a value accepted without a person was `auto_accepted` in code and "auto-checked" on screen;
- the model's reading was "read A".

The video, the README and the database would each have told a different story.
**Decision.** A grilling session settled 31 terms in `CONTEXT.md` (a glossary only). The names were then carried all the way down, not just into prose:
- Migration 0008 renames tables, columns, enum values and queue kinds in place (`report_values`, `review_queue`, `family_phones`, `auto_checked` / `already_shown` / `replaced`, `reports.resent_of`, `documents.repeat_of`, `model_read` / `table_read`, `lab_test_key`, `family_phone`) and rewrites the stored gate key.
- The code, API (`/api/values/…`), UI, eval wording, README and this log follow.
- A test fails if an old name comes back. A second test checks that every CSS class the UI uses is styled, after the rename had silently unstyled two screens.

**Why all the way down.** A glossary that the code contradicts is a translation table that every reader has to apply; nothing was live, so the cost of renaming was only the work.
**Kept.** `patient` was already the glossary term. Old audit events were renamed too and the hash chain recomputed, which was possible only because nothing was live; on a live system the log would keep its history and the migration would add a mapping instead. Git history keeps the original wording.
**Settled after the review of this step.** Three names the first pass got wrong were put to the user and changed:
- A value hidden because the same value is already shown is **already shown** (status `already_shown`): every value of a resent report, and the unchanged values of an amendment. The first pass called both `resent`, which is false for an amendment.
- A resent report links to the first through `reports.resent_of`. The identical file received again is a **repeated file** (`documents.repeat_of`): a different idea, caught at intake by the file's bytes.
- Where a document came from is its **channel**: `upload`, `whatsapp`, `demo`, `eval`, `seed`. The demo, eval and seed tools had been writing markers such as "demo" into the old sender column, which the rename had made `family_phone`. That column now holds only real WhatsApp numbers, and workers leave the `demo` channel alone.

## 071 The evaluation, in the glossary's words
**Context.** The evaluation's claims will be said on camera and judged under self-awareness, but its words ("shown facts", "read A/B", "harmless", slice letters) were never put through the glossary. Grilled with the owner on 2026-12-19, Q1–Q17, all as recommended.
**Decision.**
- **Critical error:** a shown value whose number, unit, test, patient or collection date is wrong, or which is not on the page.
- **Range error:** counted apart. Ranges are compared as numbers, flags as high / low / none. A missing flag where the page prints one is an error; out of range with no printed flag is not.
- **Silent error:** a critical error in an auto-checked value. It is the headline, its bound said in plain words over reports.
- **Names:** slices are Known layouts, New layouts, Real images and Grouping check; faults have plain names, and "harmless" is "no effect"; "Repeated rows rejected" replaces "Duplicates rejected".
- **Variance check:** 10 known-layout pages read twice with no cache.
- **Flash sample:** the gemini-3.8-flash comparison runs only on request.
- **Real images:** they gain printed collection dates from a second blind AI labeller.
**Why.** One meaning per word, and the numbers say exactly what they measure. "No effect" does not claim safety, and the bound counts reports because values on one report fail together.
**Trade-off accepted.** Older RESULTS.md runs are not comparable column for column.

## 072 Report identity: ask, never guess
**Context.** The grill of report identity found several gaps:
- one date printed two ways split a report in two;
- a report's second photo sent as its own file was never linked, and its values could be verified with no date;
- a value could be verified before anyone said whose report it was;
- a stranger's report waited in the queue forever.
**Decision.** Page headers compare parsed dates. Choosing a patient for the first time also looks for copies, and values shown again on a report with no patient reopen "whose report is this?". A file with no header asks "same report?" against the newest report from another file in the last 72 h. Verify and reject wait (409) until a report's questions are answered, and the queue serves questions first. An amendment's changed value says what it replaces and offers "keep both". "Not one of ours" rejects a stranger's report.
**Why.** A wrong patient or a hidden value is a critical error. A question costs a click.
**Trade-off accepted.** More questions for the caregiver, and a headerless file always asks.

## 073 Trust and routing: four holes closed
**Context.** The grill of trust and routing found four holes:
- 200 against "<200" counted as normal;
- the collection date was never checked against the page;
- a scanned PDF with another app's text layer counted as a clean PDF;
- decision 062's known escape: faults in the page's own text that both reads share.
**Decision.**
- A strict bound excludes itself.
- The model read cites the collection date's words (schema model_read/2), and `dates_valid` needs them to say the same date.
- Text over an image covering more than half the page is a photo.
- The 14th gate, `pixels_agree`, OCRs the pixels under each value on a text page at extract time. It runs there because routing is re-run from review and trust changes, where no page image is at hand.
- A clean report needs at least 5 verified values.
- A report finished by its last question or page dismissal counts towards trust.
- A correction outside the plausible range needs confirming.
- A verified value can be reopened.
- The brief warns about newer unchecked values.
**Why.** Each change moves values towards review, never away from it: the safe direction.
**Trade-off accepted.** Review load rises a little, and every text page costs one OCR pass (the fast test suite takes about twice as long).

## 074 Privacy: erase for real, keep less
**Context.** Erasure was promised (025) but not built. Several other things were kept or said that should not be:
- strangers' phone numbers were stored;
- the audit log named the tests an amendment changed;
- Compose passed the whole .env to the containers;
- data/LICENSE did not carry the MIT notice the labels need;
- a privacy note quoted the order number it flagged;
- "rejected" meant both a refused document and a caregiver's ruling on a value.
**Decision.**
- `python -m careledger.erase` removes a document and everything read from it, keeps the file only while a repeated file shares it, and destroys the key. The audit log keeps its entries, which no longer match anything, and records the erasure with counts.
- Strangers are kept as a keyed hash.
- Amendment and rejection reasons are counts or codes.
- Compose lists each secret by name.
- data/LICENSE carries the MIT notice, and long numbers are kept out of privacy notes.
- A refused document is `refused` (migration 0010).
- `verify` says when there is no anchor.
- A changed SEED_PASSWORD replaces the stored one.
**Why.** Keep only what is needed, and make the claims in the design true.
**Trade-off accepted.** Still not built: encryption at rest, a no-retention model provider, consent records, a separate database role for the app, server-side session revocation. Real family reports stay out of this build.
**Amended after the independent review.**
- Erasure refuses a document being read right now, and documents merged by "same report?" (not supported yet, said plainly instead of failing).
- It brings back the earlier values an erased amendment had replaced.
- "Not one of ours" applies only while a report has no patient. It locks values before the report, as routing does, and shows again what copies of the report hid.

## 075 Runtime failures are visible
**Context.** The grill of the pipeline found several failures that nobody would see:
- a document whose step gave up showed "Being read" forever;
- a quota wait looked like being stuck;
- quota waits were capped by count (48), which means 48 days or 48 minutes depending on the limit;
- a wrong key retried for 13 minutes;
- `demo record` threw away its partial answers and printed nothing while waiting;
- the dev database failed when crash recovery outlasted pgserver's 10 s.
**Decision.**
- A give-up before the document's values are written marks it "Could not be read", with the reason in the audit log. A later routing give-up leaves its values waiting in review.
- A quota wait is its own attempt outcome (migration 0009), and the Inbox shows when work resumes.
- Quota waits give up 72 h after the first. The clock is kept on the step (migration 0011), so requeue restarts it (a review finding: it first measured from the step's oldest wait, which requeue could not reset).
- A refused key or model gives up at once.
- `demo record` resumes, prints progress and records on Flash-Lite unless told otherwise, and replay takes its model from the pack.
- The dev database waits up to 120 s for recovery and never deletes its data.
**Why.** An operator must be able to tell weather from failure.
**Trade-off accepted.** No per-step timeout yet for OCR and PDF rendering (046).

**Also fixed after the independent review of step 10.**
- A value a caregiver reopened could be auto-checked again by a later re-route; it now waits for a person, like a regrouped value.
- The simulated caregiver answers "same report?" before deciding values, as the queue serves it. Otherwise the 409 would have stopped the evaluation.
- Range comparison reads Indian digit grouping (1,50,000) as one number.

## 076 Any OpenAI-compatible model can read pages, and the eval compares them
**Context.** Decision 039 chose Flash-Lite from four pages compared with 3.8 Flash, and every real run since has waited on Gemini's daily quota (500 requests for Flash-Lite, confirmed in AI Studio). "Why this model?" deserves a measured answer across models, not two Gemini sizes.
**Decision.**
- A second client speaks the OpenAI chat-completions shape, which NVIDIA NIM, OpenRouter and Mistral all accept. It sits behind the same base class as the Gemini client, so the order is unchanged: approved-source check, cache, call, error taxonomy, cache only complete answers, log the call.
- The worker picks a provider by config (`LLM_PROVIDER`, `LLM_MODEL`); Gemini Flash-Lite stays the default. Each provider reads only its own key.
- The endpoint and the model are in every cache key. There is still no fallback between models (040).
- `python -m careledger.eval --models a,b,c` runs the same sample (10 known-layout, 6 new-layout and 8 real pages by default) through each model and writes `eval/MODELS.md`: silent errors, wrong after review, model read accuracy, review rate, auto-check share, seconds per call and failed calls. A model that cannot finish keeps its row, marked "not completed" with the reason.
- Hosted NIM: the schema goes in the prompt (its hosted API schemas do not list `response_format`), and a page over 180 KB is sent as a JPEG shrunk to fit. Grounding checks cited word ids, never the image, so this changes only what the model sees.
**Why.** The model is the one part of the pipeline the gates are meant to distrust; the comparison shows how much each model leaves for the gates and the caregiver.
**Trade-off accepted.** Free hosted APIs differ in data terms: NIM's trial terms are unclear on reuse, OpenRouter depends on the model's host, and Mistral's free plan trains on your data. That is acceptable only because nothing but approved sources (synthetic reports and the privacy-checked public images) ever leaves the machine.
**What would change my mind.** Decision 039 is rewritten from the first `eval/MODELS.md`: another model with fewer silent errors and a better F1 at a usable speed replaces Flash-Lite as the default.

**Also fixed after the two-axis review of decision 076.**
- "Seconds per call" counted failed calls too, differently per provider; it now counts only calls that answered, and failed calls are their own column.
- A finish reason other than stop, length or content filter (OpenRouter's "error", or none) was treated as a truncated answer and spent the page's one re-ask; it is now "provider busy", as is a 200 answer carrying an error.
- 400, 402 (no plan) and 413 now give up at once, like a refused key, instead of retrying.
- A per-day limit waits for the provider's own reset (its reset header or Retry-After, also as a date), not Gemini's midnight Pacific.
- A config error (unknown provider, no LLM_MODEL, no base URL) gives up at once with the reason instead of crashing the step.
- The error taxonomy moved out of the Gemini module into its own (`careledger/llm/errors.py`).

## 077 Known gap: a value can be verified with no collection date
**Context.** The step 10 evaluation on real Gemini: 43 values on 6 real EkaCare images were verified by the simulated caregiver with no collection date. Each page prints one; the model read did not find it. The values went to review (photos are never auto-checked), and nothing stopped them being verified without a date, so they would reach the doctor brief undated.
**Decision.** Published as a critical error in `eval/RESULTS.md` and the README, not hidden behind the simulator ("it only checks the number"). Not fixed in this step.
**Fix when built.** Verifying a value whose report has no grounded collection date asks the caregiver for the date first (the date is the report's, so it is asked once per report), and the brief refuses an undated value.
**What it costs.** Until then a caregiver can verify an undated value; the brief shows it without a date.

**Built 2026-12-20.** `review.verify()` now accepts an optional `collection_date`, refuses to verify when the report has no collection date or only an ungrounded header date that has not yet been confirmed, validates plausibility (`date_ok`), and audits `report.collection_date_set` so the caregiver is asked once per report. The review UI prompts once per report and blocks verification until a date is entered; `review.doctor_brief()` refuses undated values as defense in depth; the simulated caregiver supplies the page's printed date when present and skips genuinely undated pages. The published `eval/RESULTS.md` remains the 2026-12-19 live Gemini run taken before this fix (never hand-edited).

## 078 Whole-project review safety fixes and fresh-clone demo check
**Context.** The whole-project two-axis review after step 10 found five safety/correctness issues plus three UI/routing bugs, and the fresh-clone Docker check uncovered a mixed-model `demo/pack.jsonl` left over from an earlier interrupted `gemini-3.8-flash` recording.
**Decision.** Fixed all with regression tests:
- **Sticky regrouped/reopened flag (`route.py`):** `always_review["regrouped"]` now stays `True` across repeated re-routes even after `review_queue.reason` is rewritten.
- **Highlighted-spot invariant (`review.py`, `ValuePanel.tsx`):** `review.verify()` refuses values with no valid `bbox` or cited words on the page; the UI hides verify/edit and allows only reject/skip; `review.doctor_brief()` filters them out as defense in depth.
- **Repeated-row trust check (`review.py`):** rejecting as `duplicate_row` keeps layout trust only when the test is actually printed more than once on that page (`_printed_times > 1`); rejecting a unique row revokes trust.
- **Erasure completeness (`erase.py`):** each value restored on another report gets a `value.shown_again` audit event; erasing a `trust_counted` report decrements `clean_verified_reports`, revokes trust if below `K`, and re-routes open reports.
- **Worker audit anchoring (`worker.py`, `route.py`, `demo/`):** worker steps sync `audit_anchor` after commit when new audit events were appended, so worker-written events (routing, grouping, give-ups) are anchored immediately.
- **UI & routing polish (`copy.ts`, `route.py`, `layouts.py`):** added plain-language review text for `pixels_agree`, `unit_matches_evidence`, and `regrouped`; `dates_valid` now uses the fallback `pages` lookup; revoked-layout detail distinguishes rejection, erasure, and correction.
- **Single-model demo pack (`demo/replay.py`, `demo/pack.jsonl`):** `RecordingClient` strips stale entries from other models/schemas when resuming `.recording`, and the 8 stale `gemini-3.8-flash` lines were removed from `demo/pack.jsonl` (12 clean `gemini-3.5-flash-lite` answers remain). Verified on a fresh clone with `docker compose up --build` (`CARELEDGER_DEMO=1`, no `GEMINI_API_KEY`) and native `python -m careledger.demo load`.
**Why.** Every change tightens the core promise and ensures a reviewer on a fresh machine can run the demo and Docker stack with zero keys.
**Trade-off accepted.** `eval/RESULTS.md` was not re-run against live Gemini quota after these fixes; the published numbers remain the verbatim 2026-12-19 run.

