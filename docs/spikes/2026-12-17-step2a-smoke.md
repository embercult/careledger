# Step 2a end-to-end run (2026-12-17)

Real API server, real worker, dev Postgres, **real Gemini (`gemini-3.5-flash-lite`, free tier)**, approved sources only:
two generated synthetic PDFs (basic, 8 rows; dense, 14 rows) and the PII-checked EkaCare photo `eka_002.png`.
Two of the documents were uploaded in the step 1 smoke test and their `pages` steps re-queued with
`python -m careledger.runner.requeue pages`; the dense report was uploaded over HTTP (the basic one again, which
linked as a duplicate and queued nothing).

## Pipeline

| Document | Words | Facts | Grounded | Matches ground truth (label + value) |
|---|---|---|---|---|
| synthetic basic (8 rows) | text layer, 105 words | 8 | 8 | 8/8 |
| synthetic dense (14 rows) | text layer, 154 words | 14 | 14 | 14/14 |
| EkaCare eka_002 (phone photo) | OCR, 128 words | 14 | 14 | not hand-labelled yet |

- 3 Gemini calls, all first-time answers (no grounding retry needed), ~10.6 s each; 0 deferrals, 0 retries; the whole
  queue drained in 48 s.
- eka_002: 4 of 14 rows have `unit_matches_evidence: fail` — the OCR misread units ("gm/md", "ff") and Flash-Lite
  wrote what the image shows. Stored unit text is the OCR word; the disagreement is shown to the reviewer (041).
- Every fact is `needs_review` (step 2 routes everything to review; auto-accept is step 3).

## Review over HTTP (transcript)

```
synthetic SYN-a64806839eb9 (basic): 8 facts, 8/8 label+value exactly match ground truth, 8 grounded
EkaCare eka_002: 14 facts, 14 grounded, unit_mismatch on 4
synthetic SYN-be653e2434e3 (dense): 14 facts, 14/14 label+value exactly match ground truth, 14 grounded
review/next -> fact Glucose post prandial 175 mg/dL bbox [103, 348, 1031, 374] row words 8
page image -> 200 image/png
verify unchanged -> {'fact_id': 'cb4eaed5-b32d-4ddd-9fcb-c43c3e12f910', 'status': 'verified', 'corrected': False}
same action again (stale version) -> 409
correct Urea 16.3 -> {'fact_id': 'b1a0a394-3eb7-4195-b3f6-545338da2d72', 'status': 'verified', 'corrected': True}
reject Total Cholesterol -> {'fact_id': '3fd3a600-d777-4515-bc91-a6d856339385', 'status': 'rejected'}
assign patient -> {'report_id': '5407be7f-6820-4c86-89d4-c58b33746c3c', 'patient_id': 1}
assign patient -> {'report_id': 'c45bd817-622d-4d8a-b661-ca913cd6d547', 'patient_id': 2}
assign patient -> {'report_id': '72061fae-3de8-4c0a-964a-a0eb0d1f5e40', 'patient_id': 1}
Sushila Devi timeline points: 2 brief analytes: [('Glucose post prandial', ['175'], 'Viplav'), ('Urea', ['16.30'], 'Viplav')]
Ramesh Kumar timeline points: 0 brief analytes: []
audit chain: True rows 56 anchor_ok True | events: {'document.duplicate': 1, 'document.received': 1, 'fact.corrected': 1, 'fact.extracted': 36, 'fact.rejected': 1, 'fact.verified': 1, 'pipeline.extract': 3, 'pipeline.pages': 3, 'pipeline.words': 3, 'report.created': 3, 'report.patient_assigned': 3}
open review items: [('fact', 33)]
```

All as designed: the stale second verify is refused (409); the correction supersedes the original with a new
verified fact; the doctor brief holds only the two human-verified values with their reviewer; the audit chain and
its anchor verify. The two documents uploaded before the audit log existed (step 1) have no intake events, which
is why only one `document.received` appears.
