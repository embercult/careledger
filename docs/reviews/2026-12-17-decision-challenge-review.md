# Decision-challenge review — 2026-12-17

Second independent review (Claude Fable 5.2), asked to challenge **every** decision in design rev 5 and decisions 001–022 — problem, stack, libraries, data model, pipeline, eval, scope, licensing, video — confirming what holds and changing what doesn't. It verified some facts on the web (PyMuPDF licence, PaddleOCR install issues, Gemini API terms, AIKosh dataset pages).

**Verdict:** the core (model proposes, code checks, human approves; word-id grounding) holds. Weak spots were the headline metric, a one-document-one-report data model, two licensing/terms problems, and five design revisions with no code against three untested assumptions.

## What held (no change)
Problem choice (001); Python backend + FastAPI; Postgres over SQLite (SKIP LOCKED, advisory locks, REVOKE all used); SQLAlchemy + Alembic; word-id grounding (004); deterministic parser as read B (007); hand-written unit table and `value_type`; wide `facts` table with JSON provenance; fact state machine; polymorphic `review_items`; hash-chained audit; three eval slices; LOINC notice; fictional labs (014); DPDP "described not built"; medications and Q&A deferred (011, 013).

## What changed (design rev 6)
| Finding | Verdict | Change |
|---|---|---|
| Fault-injection catch rate as headline is near-tautological on text PDFs | Change | Headline = critical-error rate among shown facts per slice with document-bootstrapped CIs + review rate + auto-accept-eligible share; fault injection secondary, injected at word layer and into both reads, escapes published |
| `reports.document_id` assumes 1 document = 1 report | Change | `report_pages` link table; "same report?" review question |
| PyMuPDF is AGPL-3.0; repo licence undecided | Change | **Author choice:** pypdfium2 + pdfplumber (permissive) or AGPL repo |
| Per-patient HMAC keys unusable before patient resolution | Change | Per-document random key, deleted on erasure |
| LLM-judge rubric scoring | Change | Dropped |
| EkaCare real images sent to free tier vs own anti-goal | Reconsider | Only 30–50 hand-labelled, PII-checked images ever sent; logged as its own decision |
| NidaanKosha is LLM-extracted | Caveat | Hand-verify LOINC/units/ranges for the chosen analytes |
| PaddleOCR untested; GPU in Windows Docker | Reconsider | CPU OCR; spike PaddleOCR vs RapidOCR |
| No quota arithmetic | Caveat | Quota budget table produced in the spike |
| Five revisions, no code, three untested assumptions | Reconsider | **Step 0 spike** before step 1 |
| Patient gate built after it's needed; brief late | Reconsider | Stub patient picker + minimal brief in step 2 |
| Next.js is the biggest scope sink | Reconsider | **Author choice:** FastAPI + Jinja + HTMX, or a plain TS SPA (no Next server features) |
| Job runner lacks lease fencing | Caveat | `lease_token` fenced writes + zombie-worker test |
| Exact-match tokenisation undefined; shared `row_id` couples gate and parser | Caveat | Token normalisation table; independent row clustering per consumer |
| Bounded agency asserted, not shown | Caveat | One bounded retry with grounding-failure reasons, logged in trace |
| Layout trust after one report, never revoked | Reconsider | k = 3 clean reports; revoked on any human correction |
| Image-only read B can't change routing | Caveat | Dropped for images (saves quota) |
| `traces` duplicates `steps`; cache key incomplete | Caveat | `step_attempts` per attempt; cache key + image hash, schema version, generation config |
| Competitor claim unverified | Caveat | Softened to "as far as I found" |
| Video: 11-step diagram won't land; notes stale | Caveat | Follow one value end to end; showcase notes refreshed |

## Implicit decisions now logged
No auth → two seeded users; repo licence; CPU vs GPU OCR; English-only; lab reports only; single reviewer, reviewer error unmeasured; QR secret is an accident guard; local-filesystem blobs; EkaCare-to-free-tier scope; generation settings in cache key. See decisions 023–033.

## Could not verify (to check in the spike)
Current Gemini free-tier limits and structured-output limits; Hugging Face gating/licence fields; pypdfium2, pdfplumber, RapidOCR licences; whether sampled fixtures are CC BY-SA adaptations (treated conservatively).

Sources: [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) · [Artifex licensing](https://artifex.com/licensing) · [PyMuPDF about](https://pymupdf.readthedocs.io/en/latest/about.html) · [PaddleOCR FAQ](https://www.paddleocr.ai/latest/en/FAQ.html) · [PaddleOCR #15846](https://github.com/PaddlePaddle/PaddleOCR/issues/15846) · [AIKosh NidaanKosha](https://aikosh.indiaai.gov.in/home/datasets/details/nidaankosha_100k_v1.html) · [AIKosh Eka validation set](https://aikosh.indiaai.gov.in/home/datasets/details/eka_medical_records_parsing_validation_set.html)
