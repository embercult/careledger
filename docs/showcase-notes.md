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

## Video plan (current — design rev 6)
- **0:00 Hook:** *[your real moment]*. Then, within 30 s: "I'm not using my parents' reports here — the only AI I use is a free tier whose provider may read what I send. The system enforces that." (governance as a choice, not an excuse)
- **Why it's hard:** many sources and formats; one test, five names; units differ; same report arrives twice or as two photos; two parents with similar names.
- **Core promise:** every number shown to a doctor traces to a highlighted spot on the original report and a human approval.
- **Follow one value** from a WhatsApp photo -> review with crop -> approve -> doctor brief. Then a text-PDF value auto-accepted, with every gate shown passing.
- **Bounded agency:** model proposes + one self-correction retry; code decides trustworthiness; human decides truth.
- **Failure demos (3):** misaligned value caught (and the retry log); duplicate suppressed; worker killed -> resumes (and a zombie worker's write rejected).
- **Eval headline:** critical-error rate among shown facts per slice (synthetic seen / synthetic held-out / real Indian reports) with confidence intervals, next to the review rate and auto-accept share (real images: 0%, by design).
- **Tradeoffs:** OCR word ids vs model coordinates (004); parser as second read (007); hand-built job runner vs DBOS/procrastinate (015); typed API contract generated from OpenAPI across Python/TypeScript (034); AGPL avoided (034); per-document audit key and crypto-erasure (025); what goes to the free tier and why (026); photos never auto-accept (017).
- **Reviews:** two independent AI reviews changed the design; 30 s on what they caught.
- **What's broken:** no private data yet; synthetic PDFs are cleaner than real ones; only 3 held-out layouts and <=50 real labelled images, single labeller; reviewer error not measured; tamper-evident, not tamper-proof (anchor on same disk); approved-source guard is an accident guard.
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

## Open items
- Your personal story for the opening (the moment it hurt).
- Accept the EkaCare dataset click-through on Hugging Face (your account) before the spike.
