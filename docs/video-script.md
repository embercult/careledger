# Video script (about 8 minutes)

For the Build at Damco Engineer track: problem framing → system design → trade-offs → failure modes. Numbers in
[brackets] come from eval/RESULTS.md after the final run; fill them in from there, never from memory.

| Time | Beat | On screen | Say (in your words) |
|---|---|---|---|
| 0:00 | Hook | You, or a phone full of forwarded reports | *[Your real moment: the doctor asks for the HbA1c trend and nobody can answer.]* |
| 0:30 | The rule | Inbox refusing a real photo ("no readable CareLedger test code") | "I'm not using my parents' reports. The only AI I use is a free tier whose provider may read what I send, so the system refuses anything that isn't an approved source." |
| 0:50 | Why it's hard | Two labs' reports side by side | Many sources and formats; one test, five names; units differ; the same report arrives twice or as two photos; two parents' same-day reports. |
| 1:30 | Core promise | One line on screen | "Every value in the doctor brief traces back to a highlighted spot on the original report and a caregiver's verification." |
| 1:50 | Follow one value | WhatsApp simulator sends `demo/files/photo.png` → Inbox → review card with the highlighted crop → Matches the page → doctor brief | The model proposes; code grounds it on the page; a photo always needs a person; the brief shows only verified values, with page and caregiver. |
| 3:00 | Auto-check, with every gate | A trusted layout's value, the trace view listing the 14 gates | Bounded agency: the model proposes and gets one re-ask; code decides what is trustworthy; a person decides what is true. Show `pixels_agree` and the grounded collection date. |
| 3:50 | Failure 1: misaligned value | `python -m careledger.demo misaligned` | The model cites the next row's number; grounding catches it; the re-ask is in the trace. |
| 4:20 | Failure 2: resent report | `python -m careledger.demo resent` | Same report, different file: linked, its values already shown, nothing counted twice. |
| 4:50 | Failure 3: worker killed | `python -m careledger.demo kill-worker` | The step resumes on another worker; a zombie's late write is refused by the fenced lease. One line on quota waits: the Inbox says when work resumes. |
| 5:30 | Numbers | RESULTS.md headline | [Silent errors on known and new layouts], [review rate], [model read accuracy on real images], [variance check]. Say what each means and what it doesn't. |
| 6:20 | Trade-offs | Decision log | Flash-Lite chosen by measurement (039); OCR word ids, not model coordinates (004); the table read as a second read (007) and the pixel read as a third (073); a hand-built job runner (015); photos never auto-check (017). |
| 7:00 | Reviews | `docs/reviews/` | Independent reviews at every step found real defects: the eval grading itself; a header name matching the wrong patient; the fault run that tested 1 of 20. |
| 7:30 | What's broken | README "What's broken" | Synthetic PDFs are cleaner than real ones; [escaped faults, if any]; AI-made labels for real images; few real images; the simulated caregiver never errs; one run per slice plus a small variance check; the free-tier quota wall; WhatsApp media and replies simulated; tamper-evident, not tamper-proof; no real family data until a no-retention model, consent and encryption at rest exist. |
| 8:00 | Close | Repo URL | "The design was AI-assisted and AI-reviewed; every line is mine to defend." |
