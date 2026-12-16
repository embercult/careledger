# Architecture review — 2026-12-17

Independent design and architecture review of design rev 3, run with Claude Fable 5.2 as a separate reviewer that read only the design doc. Its verdict: *the core is sound (model proposes, code checks, human approves; provenance from OCR word ids) but the eval would flatter itself, a few rules contradicted each other, and scope was about twice what the goal needs.* All findings below were handled in design rev 4.

| # | Severity | Finding | Disposition in rev 4 |
|---|---|---|---|
| 1 | Critical | Eval is circular: same author writes templates and parser; thresholds tuned on the eval set | 3 held-out layouts reported separately; dev/test split; **fault-injection catch rate** as headline; limitation stated in video |
| 2 | Critical | Grounding proves a value is on the page, not that it belongs to that row; fuzzy numeric match unsafe ("1.0" vs "10") | Exact numeric token match; same-row check for label/value/unit/range |
| 3 | Critical | Read A and B not independent on scans (same OCR words) | Read B on scans gets the image only; photos/scans never auto-accept |
| 4 | Critical | `is_synthetic` was an honour-system flag | HMAC-signed QR token on every generated page, verified locally before any Gemini call |
| 5 | Critical | Contradictions: Q&A source, promise vs timeline, unique sha256 vs duplicate links, signature before patient resolution, missing lifecycle states | All fixed: promise scoped to doctor brief; sha256 not unique; signature after patient step; `suppressed_duplicate`, `superseded`, reassignment transitions added |
| 6 | Important | Audit: plain hashes of lab values brute-forceable; concurrent appends fork the chain; superuser can rewrite | HMAC with per-patient key (destroyed on erasure); advisory-lock serialised appends; head anchored to file; "tamper-evident, not proof" |
| 7 | Important | Erasure missed LLM cache and workflow checkpoints | Cache keyed by document; steps pass references, not payloads |
| 8 | Important | DBOS listed late but shapes everything; retrofit = rewrite | Replaced by a small Postgres job runner built from step 1 (decision 015) |
| 9 | Important | Free-tier handling thin: prompt changes re-spend quota, truncation, 503/safety blocks, demo burns quota | Dev subset; finish-reason check + page splitting; distinct error handling; per-minute vs per-day waits; cache-warmed demo mode |
| 10 | Important | pHash collides across reports from the same template | Dropped; content signature + amended-report handling |
| 11 | Important | Fuzzy LOINC matching will confuse fasting/PP glucose etc.; no handling of "<0.01", "Negative" | Exact alias only can auto-accept; `value_type`; hand-written unit table |
| 12 | Important | Scope too wide; missing trace, threat model, real-data section | 15–20 analytes; meds/Q&A/email → stretch; encryption/consent → described; generator + eval moved to step 1; trace, threat model, real-data/scale section added |
| 13 | Minor | Missed failures: password PDFs, mojibake, hybrid/rotated pages, cross-page tables, prompt injection, rubber-stamping, concurrent reviewers, slow webhook | All added to failure table; bulk confirm removed |
| 14 | Minor | `layout_fingerprint` undefined | Defined (lab name + header words + column bands) |
| 15 | Minor | "Agent" naming vs design that rejects agents | Reframed as **bounded agency**; named where a freer agent would fit later |

**Video advice adopted:** 3 failure demos instead of 10 beats; more time on tradeoffs and "what's broken".
