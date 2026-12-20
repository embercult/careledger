# Showcase notes

Working notes for the README and the 5–10 minute video. Update as the build goes; the video should be assembled from this file.

## What Damco asked for (from the challenge page)
- Engineer track: public repo + 5–10 min video.
- Video outline: **problem framing** (what & why it's hard) → **system design** (architecture, components, data flows) → **tradeoffs** (key decisions, alternatives, what would change your mind) → **failure modes** (what breaks, how the system behaves).
- Scored on: problem identification, technical understanding, scoping, self-awareness. "Not looking for polish, looking for understanding." AI use is explicitly allowed.
- Submit by email to the hiring address; then code review (~5 business days), 20-min discussion, culture screen.

## Research trail (how the problem was chosen)
1. Read the challenge page and researched Damco: AI-first, insurance flagship (InsureEdge, BrokerEdge), agentic use cases (intake, FNOL, claims routing) always framed with **governance** (human oversight, audit trails).
2. My three lived problems scored against: real + personal, needs a system, interesting failure modes, demoable solo, not generic → see decision 001.
3. Screened Indian-metro pain points (news coverage of Reddit/forum threads); "parents' reports scattered everywhere" was one I've lived.
4. Competitor scan: Eka Care (closest), DRiefcase, Kept, MedNode, ABHA PHR apps, lab apps. Gap = trustworthy, verified, auditable record for a caregiver.
5. Tech research: OCR vs vision-LLM grounding, LOINC licensing, dedupe, eval methods, WhatsApp Cloud API, orchestration options, DPDP Act, free AI tiers.

## Video outline (current — design rev 8)
- **0:00 Hook:** Lived South Delhi clinic moment (heavy breathing, old CBC/thyroid records scattered across WhatsApp & home folder). Then, within 30 s: "I'm not using my parents' reports here — the only AI I use is a free tier whose provider may read what I send. The system enforces that." (governance as a choice, not an excuse)
- **Why it's hard:** many sources and formats; one test, five names; units differ; same report arrives twice or as two photos; two parents with similar names.
- **Core promise:** "Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification."
- **Follow one value** from a WhatsApp photo -> review with crop -> approve -> doctor brief. Then a text-PDF value auto-checked, with every gate shown passing.
- **Bounded agency:** model proposes + one self-correction retry; code decides trustworthiness; human decides truth.
- **Failure demos (3):** misaligned value caught (and the retry log); resent report not shown twice; worker killed -> resumes (and a zombie worker's write rejected).
- **Eval headline:** critical-error rate among shown values per slice (synthetic seen / synthetic held-out / real Indian reports) with confidence intervals, next to the review rate and auto-check share (real images: 0%, by design).
- **Tradeoffs:** cheaper model chosen by measurement, not taste (039); OCR word ids vs model coordinates (004); table read as the second read (007); hand-built job runner vs DBOS/procrastinate (015); typed API contract generated from OpenAPI across Python/TypeScript (034); AGPL avoided (034); per-document audit key and crypto-erasure (025); what goes to the free tier and why (026); photos are never auto-checked (017).
- **Reviews:** two independent AI reviews changed the design; 30 s on what they caught.
- **What's broken:** no private data yet; synthetic PDFs are cleaner than real ones; only 3 held-out layouts and <=50 real labelled images, single labeller; caregiver error not measured; tamper-evident, not tamper-proof (anchor on same disk); approved-source guard is an accident guard.
- **Say it:** the design was AI-assisted and AI-reviewed; every line is mine to defend.

## Independent reviews (great "self-awareness" material)
An independent architecture review (Claude Fable 5.2, reading only the design doc) found 5 critical issues in rev 3 — most importantly that the eval would grade itself and that grounding didn't catch values taken from the wrong row. All 15 findings and their fixes: [reviews/2026-12-17-architecture-review.md](reviews/2026-12-17-architecture-review.md). Worth 30 seconds in the video: "here's what a reviewer caught and what I changed."

A second review challenged every decision (stack, libraries, data model, eval, licences): [reviews/2026-12-17-decision-challenge-review.md](reviews/2026-12-17-decision-challenge-review.md). It changed the headline metric, found the PyMuPDF AGPL issue, and pushed for a spike before more design.

## Things to capture during the build
- [ ] Screenshots/GIFs of each video beat
- [ ] Eval numbers per slice (seen synthetic / held-out synthetic / real EkaCare) + review rate
- [ ] Bugs found and how they were caught (great "self-awareness" material)
- [ ] Any decision reversed, with the reason (append to the decision log)
- [ ] Time spent per phase

### Captured in the step 0 spike ([findings](spikes/2026-12-17-spike-findings.md))
- [x] Overlay of OCR/PDF word boxes on the synthetic page ([crop](spikes/img/synth_basic_overlay_crop.png)) — proof the pixel mapping is right.
- [x] **Best story — "the model was right, my check was wrong":** on a tilted phone photo every value Gemini cited was correct, but 6/14 rows failed the same-row check (unit column ~70 px higher across the page). Tilt correction with a ±2° cap → 12/14, and next-row values still fail. Twist: the one-angle correction fixed 6 steep rows and *broke* 2 level ones. The photo's tilt varies down the page, so the real fix is per-line angles. Show the before/after table and the test that pins both directions (decision 038).
- [x] **The 8-hour hang:** a Gemini call with no timeout froze the run overnight; now 180 s + retry, test first (040). Good "failure modes" beat.
- [x] **Quota made a design decision:** 3.8 Flash ≈ 12 days per full eval on the free tier; Flash-Lite ≈ 0.5 day and cited the *same value word ids* on every page both models read → Lite for the pipeline, Flash on a 20-page comparison (039).
- [x] OCR bake-off: RapidOCR 8–24 s vs PaddleOCR 350–678 s per image at similar confidence (036).
- [x] Watermark text leaking into values ("Y0.21") → filtered rotated characters by text matrix.
- [x] **The reviewer caught me:** the final independent review found a timeout fix that caught the wrong exception class, a prefix-match bug (`4.5` grounding on `4.5-11.0`), a test that passed on broken code, and 5 overstated claims in the findings. All fixed or reworded; the numbers held (see findings, "Final review").
### Captured in step 1 ([smoke test](spikes/2026-12-17-step1-smoke.md))
- [x] **Crash resume, for real:** a test starts a worker process, kills it mid-step, and a second worker finishes the step as attempt 2 with the first recorded as `lease_lost`; a zombie's late write is fenced out (decisions 015, 029, 046).
- [x] **A test that proves itself:** removing the advisory lock makes the simultaneous-duplicate-upload test fail 3 of 3 runs; removing the heartbeat makes the long-step test fail.
- [x] **Governance at the door:** the smoke transcript shows an unchecked real image rejected (`pii_not_checked`), an unsigned photo rejected (`qr_unreadable`), and neither file stored (decisions 043, 045).
### Captured in step 2a ([run](spikes/2026-12-17-step2a-smoke.md))
- [x] **Real end to end:** 2 synthetic reports and a real Indian lab photo → 36 values, all grounded, synthetic ones 22/22 exact against ground truth, 3 Gemini calls, 48 s.
- [x] **"The plan was wrong, the data said so":** the planned OCR-line-angle rule grounded 11/14 on the real photo because OCR boxes report 0° for 1° tilts; the neighbour-slope rule gets 14/14 and still rejects every next-row and previous-row citation (decision 048).
- [x] **Governed review:** verify / correct (the old value is replaced, its page reference kept) / reject with reason; a second click on stale data gets 409; the doctor brief holds only verified values with the caregiver's name; the audit chain verifies.
### Captured in step 2b
- [x] Screenshots from the end-to-end browser run (synthetic data): [review](img/review.png) (cited words highlighted on the original page), [timeline](img/timeline.png), [brief](img/brief.png), [inbox](img/inbox.png) (plain-language rejection).
- [x] **Video beat:** press Enter through a report's values while the crop follows each row, pick the parent with "1", print the brief — every value says which page it came from and who checked it.
### Captured in step 3
- [x] **The governance demo, end to end in a browser:** three clean reports earn the layout's trust; a fourth report's normal values are auto-checked (hollow, labelled, never in the brief), its abnormal value waits with "outside the printed range"; one correction revokes trust and every auto-checked value returns to review (`devseed --trusted-demo`, e2e `test_auto_accept_flow`).
- [x] **Trace screen:** every step attempt, every Gemini call, and a value × gate table — "why was this auto-checked?" answered on one page.
- [x] **Found by building it:** the generator's auto-sized table columns gave every report a different layout fingerprint; LOINC codes verified via NLM after loinc.org blocked fetches.
- [ ] Screenshot of a generated synthetic report (QR bottom-right, SYNTHETIC watermark) for the video.
- [ ] Screenshot: `read_a_results_lite.md` table and the eka_002 overlay with the cited boxes (redo when the review UI exists).

### Captured in step 4 ([results](../eval/RESULTS.md))
- [x] **Headline:** 0 wrong among 124 auto-checked values on 20 synthetic reports; held-out layouts and real images auto-check nothing (safe, but no time saved there).
- [x] **Fault injection, honestly:** every Gemini-only fault caught. 4 of 15 faults in the page's own words escaped, because both reads see them and they still look normal (uric acid 5.6 → 5.7). This is the designed limit; the answer is a pixel-level third read (decision 062).
- [x] **Self-awareness gold:** the first fault run said "20 of 20 caught". The independent review found my harness had revoked trust after fault 1, so only 1 of 20 was a real test. Fixed, rerun, escapes published.
- [x] **The eval caught a real product bug:** the first run showed 48 "critical errors" on real images, all units. OCR read "g/dL" as "7p/6" and the app preferred it. Now a disputed unit on a photo needs an explicit choice (decision 061).
- [x] **Held-out:** the table read never agreed on new layouts, so trust did not transfer. The model kept "*" in 21 values on one layout and review caught all. Only the unit display changed after the freeze, and it is stated.
- [x] **AI labels, stated** (decision 058). The S.I.-unit lines the labels omitted showed up as "duplicates" until traced to their cause.
- [x] 3.8 Flash comparison sample: replaced by the multi-model comparison (decision 039 amended); was not reported (first run: timeouts until the daily quota ran out; second: the model was "experiencing high demand"). Rerun later with `--slices none`-style sample only.

### Captured in the real runs on 2026-12-19 ([results](../eval/RESULTS.md), [models](../eval/MODELS.md))
- [x] **Headline:** 0 wrong among 111 auto-checked values on 18 synthetic reports (39 % auto-checked); new layouts and real images auto-check nothing. Model read F1 100 % / 86 % / 93 %.
- [x] **Fault injection now clean:** 20 of 20 caught, 0 escaped. The 4 page-word faults that escaped in step 4 are caught by the pixel read (decision 062).
- [x] **Self-awareness gold, again:** 43 values on 6 real images were verified with no collection date. The simulator would have let me call it a quirk; it is published as a gap (decision 077).
- [x] **Model choice, honestly:** five free models tried on the same 24 pages; only Flash-Lite finished. Gemma "high demand", NIM image screening down, OpenRouter rate-limited, Mistral key refused (decision 039 amended).
- [x] **Demo pack recorded:** 20 real Gemini answers for the 10 demo files; `demo load` works with no key.

### Captured in step 5
- [x] **The governance story continues:** the parent is chosen from the header only when the name is the whole patient field, unique and printed; otherwise the app asks. Grouping check: 40 right, 0 wrong, 5 asked.
- [x] **Demo for the video:** `devseed --grouping-demo` produces a resent report (not shown twice, with an Inbox note), an amended one ("changed from X in the report of …") and a report in two files ("Same report?" with both pages, Y/N, Enter does nothing).
- [x] **Self-awareness gold, again:** the independent review found "Patient Name: Anita Rao · Ref. By: Dr. Ramesh Kumar" would have put the report under Ramesh Kumar, and two parents' same-day reports with unread names could hide each other's values. Fixed with a test each; decisions 063/065 carry "amended after review" notes.
- [x] **Found by the eval tooling:** a run that hit the daily quota overwrote RESULTS.md with empty tables. Incomplete runs now go to RESULTS.partial.md.
- [x] Rerun slices A–C on step 5+ code after the quota reset (completed 2026-12-19; published in `eval/RESULTS.md` and `eval/MODELS.md`).

### Captured in step 6
- [x] **Failure demos as one-liners** (`python -m careledger.demo …`): a real worker process killed mid-step and resumed after its lease (the killed worker's token is then rejected); a quota wait that spends no attempt; a misread caught by grounding; a resent report not shown twice. Each prints a short, true story with a trace link.
- [x] **Demo mode:** Gemini's real answers replayed from a pack keyed by page content, so the video does not depend on the free tier being up. A miss never falls back to a live call.
- [x] Record the pack (`python -m careledger.demo record`) — single-model `gemini-3.5-flash-lite` pack verified on fresh-clone Docker Compose & `demo load` (decision 078).
- [x] Docker: run on 2026-12-18. A synthetic report went through all four steps in the containers to values in the review queue. The first run found a missing runtime dependency, which is now pinned by a test.

### Captured in step 7
- [x] **The one-value story can start on WhatsApp:** `whatsapp.simulator send` → signed webhook → inbox → the same pipeline → "Report received…" reply → review → brief. The Inbox shows "WhatsApp · Mum".
- [x] **Security choices to say on camera:** signature over the raw body, retries are no-ops (unique message id), strangers are dropped (their number and message id are kept, no content), bodies over 1 MB are refused unread, and the same approved-source guard and size limit as uploads apply.
- [ ] Live Meta (Graph API media and replies, a tunnel): stretch goal, not built. Say so.

## Open items
- ~~Accept the EkaCare dataset click-through on Hugging Face~~ — done.
- ~~Confirm the free-tier limits in AI Studio~~ — done 2026-12-19: 3.8 Flash 5 RPM / 20 RPD, Flash-Lite 15 RPM / 500 RPD, both 250k TPM, as the quota table assumed.

## Time per step (from git timestamps, wall clock, including waits for quota and reviews)
| Step | Planned | Roughly |
|---|---|---|
| Design, reviews, spike | 2026-12-17 | ~10 h |
| 1 Foundations | 12-17 11:42 | ~1.5 h |
| 2a Pipeline | 12-17 13:16 | ~2.5 h |
| 2b UI | 12-17 15:46 | ~1 h |
| 3 Routing | 12-17 16:45 | ~2.5 h |
| 4 Evaluation | 12-17 19:07 | ~7.5 h (real Gemini runs, outages) |
| 5 Grouping | 12-18 02:44 | ~1 h |
| 6 Demo and Docker | 12-18 03:49 | ~0.5 h |
| 7 WhatsApp | 12-18 04:17 | several hours with step 8 |
| 9 Vocabulary | 12-18 | most of a day, grills included |
| 10 Grilled fixes | 12-19 00:30 | ~5 h before the real runs |
