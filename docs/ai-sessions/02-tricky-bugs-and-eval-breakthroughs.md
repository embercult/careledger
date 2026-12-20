# Session Excerpt 2: Tricky Bugs, Grounding & Evaluation Breakthroughs

**Tool:** Claude Code Desktop (Claude Opus 5.5 + independent Claude Fable 5.2 reviewer subagents)  
**Session:** `59a7c73a-9776-4106-8b5b-959b3c664539` (2026-12-17)  
**What this shows:** Three real engineering turning points where measurements and independent reviews disproved assumptions and changed the system:
1. **Part A (Step 0 Spike):** The 8-hour no-timeout Gemini hang (decision 040), the tilted phone photo `eka_002` grounding breakthrough (decision 038/048), RapidOCR vs PaddleOCR benchmark (036), and Fable's final spike review catches.
2. **Part B (Step 4 Eval):** Live eval exposing garbled OCR units (`7p/6`, decision 061) and the independent review uncovering that the initial '20 of 20 faults caught' headline only tested 1 of 20 faults — leading directly to the pixel read (`pixels_agree`, decisions 062 & 073).
3. **Part C (Step 5 Grouping):** Independent review catching a two-column header (`Patient Name: Anita Rao · Ref. By: Dr. Ramesh Kumar`) matching the referring doctor as the patient (decision 063).

## Part A — 8-Hour Timeout Hang, `eka_002` Tilt Grounding & Spike Review

---
## 🧑 User — 2026-12-17 05:08

this step has been running for 8 hours almost

**🤖 Claude — 2026-12-17 05:08**

Now the two failing tests first.

**🤖 Claude — 2026-12-17 05:09**

Both tests fail as expected (red). Now the fix: a 3-minute per-request timeout, and timeouts are treated like a 503: retry, then skip.

**🤖 Claude — 2026-12-17 05:10**

You're right. The run wasn't working for those 8 hours; it was stuck. The first two (synthetic) pages finished by 02:43. Then the call for the first real EkaCare image never came back, and our code waited forever because it never set a time limit on Gemini requests. I should have caught that sooner instead of assuming it was still going.

**Fixed:**
- Each Gemini call now gives up after 3 minutes. The slowest page so far took about 2 minutes.
- A timed-out call is retried with the same waits as a "server busy" error. After the last try the page is marked as failed and the run moves on.
- The run now prints a line for each page as it goes, so a stuck call shows up right away. Before, the log stayed empty.
- I wrote the two tests first and watched them fail. The full suite now passes: 26 passed, 1 skipped.
- Committed as `325420e`, and logged as a decision for the findings write-up.

**Running now:** only the three real EkaCare pages (eka_002, eka_004 and eka_005). The synthetic pages already gave the same result twice, so I'm not spending free-tier requests on them again. The worst case is now about 40 minutes, if every try times out; normally it should take a few minutes.

When it finishes I'll commit the results and move on to the Flash-Lite comparison and the findings write-up.

**🤖 Claude — 2026-12-17 05:18**

The check also compares the unit's box with the label's. Let me check where the units sit.

**🤖 Claude — 2026-12-17 05:18**

Three fail as expected. The fourth already passes because it pins down the current bug. Now the fix:

**🤖 Claude — 2026-12-17 05:19**

Before moving on, I'll check that the committed extraction files don't carry any names from the real images.

**🤖 Claude — 2026-12-17 05:19**

The re-run on the real reports worked: Gemini read 2 of the 3 pages, and every value it cited is the correct number on the page. eka_005 was skipped because Gemini answered "busy" on all 4 tries.

**Results on real reports** (gemini-3.8-flash, committed as `73002b7`):

| Page | What it is | Rows read | Values correct | Passed the full check |
|---|---|---|---|---|
| eka_002 | Phone photo of a printout | 14 | 14 / 14 | 12 / 14 (8 / 14 before the fix) |
| eka_004 | Digital report | 1 | 1 / 1 | 1 / 1 |
| eka_005 | Digital report | not read | — | — |

**The finding for the video:** on the phone photo, Gemini picked the right words every time, but our own check that a value sits on the same row as its label was failing.
- **Cause:** the photo is slightly tilted. The units column on the far right sits about 70 px higher than its label, about half a row.
- **Fix, test first:** the check now estimates the page's tilt and corrects for it. The tilt is capped at 2°, so a value taken from the next row (about 150 px away) is still rejected. The synthetic pages still score perfectly, and all 30 tests pass.
- **Still failing:** 2 rows near the top, because the photo's tilt changes down the page. A single page-wide correction can't fit that, so those rows go to human review rather than being accepted. Fixing it properly means using each OCR line's own angle, or straightening the image before OCR; I'll put that in the findings.

The committed results contain no patient names: the dataset blanks them, and Gemini returned empty name fields.

**Running now:** the same 5 pages on Flash-Lite, which also retries eka_005. The question is whether the cheaper model is accurate enough to carry the test runs, given 3.8 Flash's limit of about 20 requests a day. After that I'll write the step 6 findings.

**🤖 Claude — 2026-12-17 05:20**

Flash-Lite matched 3.8 Flash on every page and was 5–10× faster. One more check: do the two models read the same values on the real page?

**🤖 Claude — 2026-12-17 05:21**

The step 5 comparison is done. Now I'll close steps 4 and 5 formally in the progress ledger, with a full test run.

**🤖 Claude — 2026-12-17 05:21**

Steps 4 and 5 are closed (30 passed, 1 skipped). Starting step 6, the findings write-up. I'll read its brief first.

**🤖 Claude — 2026-12-17 05:22**

I have everything I need. Writing the findings doc now.

**🤖 Claude — 2026-12-17 05:22**

I need to check one figure: the 503 count. The summary table also still has older numbers (9 days and 0.35) that don't match the budget section, so I'll fix those too.

**🤖 Claude — 2026-12-17 05:23**

Logged calls: 3.8 Flash had 6 successes and 4 "busy" (503) errors; Lite had 5 successes and no errors. The earlier crash and the hung call were never logged. Correcting the doc:

**🤖 Claude — 2026-12-17 05:23**

Now the decision log: 036–041, plus index rows.

**🤖 Claude — 2026-12-17 05:23**

Now the design doc, revision 7.

**🤖 Claude — 2026-12-17 05:23**

Next: cross-reference the amended decisions in the index, and update the showcase notes.

**🤖 Claude — 2026-12-17 05:24**

All 30 tests pass, and each of the six questions has its own answered section. Committing step 6.

**🤖 Claude — 2026-12-17 05:24**

All six spike steps are done. Last comes the independent review of the whole branch. I'll build the review package.

**🤖 Claude — 2026-12-17 05:25**

The spike's write-up is finished and committed. The final independent review of the whole branch is running now on Fable, the most capable model.

**Since the hang:**
- **Real reports:** Gemini cited the right value on every row it read, so the core design bet holds on real data. On the phone photo, our own same-row check was what failed (the photo is tilted), not Gemini. With tilt correction, 12 of 14 rows pass. The other 2 go to human review instead of being accepted.
- **Flash-Lite vs 3.8 Flash:** Lite cited the same word ids on every row of the real photo and read the page 3.8 Flash couldn't reach because it kept answering "busy". It was 5–10× faster. This decides the quota question:
  - One full eval is about 240 Gemini calls.
  - On 3.8 Flash's free tier that is about 12 days.
  - On Flash-Lite it is about half a day.

  So the pipeline uses Lite, 3.8 Flash runs on a 20-page comparison sample, and the eval keeps its planned size.
- **Findings write-up:** the [findings doc](docs/spikes/2026-12-17-spike-findings.md) answers all six spike questions with evidence. Decisions 036–041 are in the log, the design moved to revision 7, and the video notes have the new material: "the model was right, my check was wrong" and the 8-hour hang.
- **Commits:** `325420e`, `73002b7`, `53f3493`, `d4aacbc`. All 30 tests pass (1 skipped).

When the review comes back, I'll fix any Critical or Important findings with tests first. Then I'll give you the full list of decisions I made on your behalf and the minor issues I put off. Nothing gets merged or pushed without you.

**One thing from you:** check the free-tier daily limits for gemini-3.8-flash and gemini-3.5-flash-lite in [AI Studio](https://aistudio.google.com/rate-limit). The quota table uses third-party figures; the conclusion holds unless Lite's limit is under about 200 a day.

**🤖 Claude — 2026-12-17 05:31**

The review found no critical problems and nothing that reverses a decision. It found 9 important issues: 4 code or test bugs and 5 claims in the write-up the evidence doesn't back. I agree with all nine after checking them. I'll fix them in one pass, starting with the code, test first.

**🤖 Claude — 2026-12-17 05:31**

Confirmed: the SDK raises `httpx2.ReadTimeout`, which our retry code doesn't catch. Writing the tests that should have caught it, plus a stronger pixel-scale test:

**🤖 Claude — 2026-12-17 05:31**

The `httpx2` timeout test fails as it should. The new pixel-scale test passes on correct code, so I'll check it actually catches the bug by breaking the scale on purpose:

**🤖 Claude — 2026-12-17 05:31**

The new test catches unscaled boxes and the old one doesn't, which confirms the reviewer's point. The file is restored. Now the timeout fix:

**🤖 Claude — 2026-12-17 05:32**

Timeouts are fixed: 32 passed. Next, strict value matching and the skew estimate. Tests first:

**🤖 Claude — 2026-12-17 05:32**

Six fail as expected. Now the fix:

**🤖 Claude — 2026-12-17 05:32**

42 passed. Next: the call log records the model and a timestamp, and text-layer pages get no tilt correction. Test first:

**🤖 Claude — 2026-12-17 05:33**

All 10 pass. The scoring rules changed, so I'll re-score every committed result with the new code; no new Gemini calls are needed.

**🤖 Claude — 2026-12-17 05:33**

Now correcting the write-up's claims against the evidence.

**🤖 Claude — 2026-12-17 05:34**

Let me check the line-order claim about the call log against the file.

**🤖 Claude — 2026-12-17 05:34**

The call log matches the doc. Now the matching corrections in the decision log and the results notes:

**🤖 Claude — 2026-12-17 05:34**

Only the Lite table row matches, and it's correct: Lite did run on all 5 pages. Last, the showcase note for the tilt story, which got better:

**🤖 Claude — 2026-12-17 05:35**

The step 0 spike is finished. Everything is on the `spike/step0` branch: 17 commits, 43 tests passing and 1 skipped. Nothing has been merged or pushed; the repo has no remote yet.

**The 8-hour stall** was one Gemini call that never returned, because no time limit was set. Calls now give up after 3 minutes and retry. The final review then found my first fix caught the wrong kind of timeout error, so a real timeout would still have crashed the run; that's fixed and tested now. The retry hasn't yet happened against the live API.

**What the spike found** (full write-up in the [findings doc](docs/spikes/2026-12-17-spike-findings.md)):
- **OCR:** RapidOCR, about 25× faster than PaddleOCR at similar confidence and much easier to install. I chose it on speed and install; I didn't compare their accuracy word for word.
- **The core bet holds:** Gemini cited the right words on a 45-row page and on real Indian lab reports. On the tilted phone photo, Gemini was right and our row check was wrong. A one-angle tilt correction fixed 6 rows but broke 2 nearly level ones, so the proper fix is per-line angles from the OCR. That's a good story for the video.
- **Quota:** one full eval on gemini-3.8-flash would take about 12 days of free quota. gemini-3.5-flash-lite cited the same values on the 4 pages both models read, was 3–22× faster per page, and needs about half a day per eval. So Lite runs the pipeline, 3.8 Flash runs a 20-page comparison sample, and the eval keeps its planned size.
- **Licences** are all permissive, so the repo stays MIT. EkaCare has 218 lab reports, plenty to hand-label 30–50.
- Decisions 036–041 are logged, the design is at revision 7, and the [video notes](docs/showcase-notes.md) are updated.

**Final review** (Fable, independent): no critical issues and nothing that reverses a decision. It found 9 important ones, all fixed or reworded:
- **Code:** values matched on prefix only (`4.5` passed against the range `4.5-11.0`); the tilt estimate had three weaknesses; the call log didn't record model or time.
- **A test** passed even when the code was broken.
- **The findings doc** overstated 5 claims.

I re-scored every result with the fixed code and the numbers didn't change.

**Rulings I made**, in order, each with its cost if wrong:
1. Installed Python 3.12 through uv. Cost: none.
2. Committed the docs first as the branch base; tightened what's git-ignored. Cost: none.
4. Moved the virtualenv to `C:/Users/vipla/.venvs/careledger`, because PaddleOCR hit Windows' path-length limit. Cost: every uv command needs `UV_PROJECT_ENVIRONMENT` set (noted in the README).
5. Made PaddleOCR an optional install. Cost: none.
6. Generated the synthetic reports and their answer key from the same rows, with a stricter exact-value check. Set the dense report in 7.6 pt so it fits one page. Cost: none.
7. Disabled Paddle's oneDNN acceleration and made its test opt-in. Cost: Paddle breakage would go unnoticed in normal runs.
8. Let tests inject a fake Gemini client, and used the current SDK's schema field. Cost: none.
9. Chose gemini-3.8-flash for the spike runs. Cost: re-run on another model.
10. Ran Paddle on only 3 of the 10 images (about 5 minutes each). Cost: weaker evidence about Paddle.
11. **I did the personal-data check on eka_002, 004 and 005 myself**, as you delegated. Cost: if any image still carries personal details, a copy went to the free tier.
12. Added the 3-minute timeout and re-ran only the real pages. Cost: a page slower than 3 minutes gets recorded as failed.
13. Added the one-angle tilt correction. Cost: some correct rows on curled photos go to review.
14. Made Flash-Lite the main model. Cost: if the larger eval shows Lite is worse, the 20-page comparison will show it.
15. Kept the tilt cap as a fixed 2° angle rather than relative to row spacing. Cost: on a dense photo it could let a next-row value through; this is a test case for the step 2 plan.

**Small fixes I put off:**
- The unicode test doesn't cover `³` or the unicode minus sign.
- The unit check passes when the unit is empty.
- "Recall" counts values found, not label–value pairs.
- The runner hard-codes the approved-source flag; the manifest filter is the real check.
- Connection errors crash a run and lose unsaved results.
- The 429 test doesn't check logging.
- `install_log.md` contains your Windows user path.

**What I need from you:**
1. Look once at `data/raw/eka/eka_002.png`, `eka_004.png` and `eka_005.png` and confirm no personal details remain (ruling 11).
2. Check the free-tier limits for both models in [AI Studio](https://aistudio.google.com/rate-limit). The quota decision flips only if Flash-Lite allows under about 200 requests a day.
3. Your personal story for the video's opening.

How do you want `spike/step0` integrated: make it `main` here (main has no commits yet), push it to a new GitHub repo, or keep it as a branch for now?

---

## Part B — Garbled OCR Unit (`7p/6`) & The '1 of 20 Faults' Review Catch

**🤖 Claude — 2026-12-17 19:27**

The full backend suite is still running. I'll rerun the evaluation once it passes.

So far this round I've fixed:
- **A product bug the eval exposed:** on photos of reports, the app showed the OCR's garbled unit ("7p/6" instead of g/dL) on values people verified. It now shows Gemini's reading and keeps the OCR text as evidence for the reviewer. This is decision 061.
- **Three scoring bugs in my evaluation code:**
  - the simulated reviewer never checked units;
  - duplicates pushed recall to 103 %;
  - the test stand-in cited the wrong word when two rows share a value.

**🤖 Claude — 2026-12-17 19:31**

All 330 backend tests pass. Ruff reports 94 issues; checking whether any come from today's changes:

**🤖 Claude — 2026-12-17 19:31**

Lint goes from 93 issues before today's changes to 94 after, so one is new. Finding it:

**🤖 Claude — 2026-12-17 19:34**

The new message test caught something useful: a deferred step stores no error text, so the message would say "after None". Checking where a deferral records its reason:

**🤖 Claude — 2026-12-17 19:36**

The message now gives the real reason. I'm updating the test's expected wording to match.

**🤖 Claude — 2026-12-17 19:36**

Now rerunning the full evaluation with real Gemini.

**🤖 Claude — 2026-12-17 19:36**

While it runs, I'm committing the fixes.

**🤖 Claude — 2026-12-17 19:37**

I've committed two fixes:
- **The product bug** (`a03a473`): on photos the app now shows the unit Gemini read instead of the OCR's garble.
- **The evaluation fixes** (`d6e34cd`): scoring corrections plus decisions 059–061 (the simulated reviewer's rules, what counts as a critical error, and the unit rule).

The full evaluation is rerunning with real Gemini, and I'll write up the results when it finishes. Lint shows no new issues from these changes. The project has 93 older ruff issues, which I've left as they are. The backend suite passed (330 tests, 1 skipped) before a last small change to the evaluation code, and that code's own tests pass.

Two findings already worth keeping for the write-up:
- **Held-out layouts (slice B):** the second reader never agreed with Gemini on any of the three layouts it hadn't seen, so every value went to review. That's the safe outcome: no unfamiliar layout gets auto-accepted.
- **Asterisk layout:** Gemini kept the asterisk as part of 21 values (it read "\*10.3" instead of 10.3). Review caught every one. I'm deliberately not tuning for this: the parser was frozen before the held-out test, and adjusting now would invalidate it.

**🤖 Claude — 2026-12-17 19:57**

Now the README results section and the showcase notes.

**🤖 Claude — 2026-12-17 19:57**

Results committed (`37395dd`). Now the independent review of the whole step 4 branch, on a fresh model that hasn't seen my reasoning.

**🤖 Claude — 2026-12-17 19:58**

The step 4 results are committed (`37395dd`) on the `step4/eval` branch. An independent reviewer on a fresh model is now checking the whole branch before I merge it to `main`.

**Results with real Gemini (free tier):**

| Slice | What it is | Values shown | Wrong values shown | Auto-accepted |
|---|---|---|---|---|
| A | 24 synthetic reports, in the layouts the parser was built on | 282 | 0 | 43 %, none wrong |
| B | 12 reports in 3 layouts written after the parser was frozen | 154 | 0 | none |
| C | 31 real Indian lab images, labelled by an AI | 199 | 0 | none (images never auto-accept) |

I also deliberately corrupted values on a trusted layout in four different ways; all 20 were caught.

**What the numbers mean:**
- **New layouts:** the second reader never agreed with Gemini on them, so the app trusted none and sent everything to review. That's safe, but saves no time on a layout it hasn't seen before.
- **Asterisks:** on one new layout Gemini kept the "\*" in 21 values (it read "\*10.3"). Review caught all of them. I didn't tune for this, because the parser was frozen before the test.
- **Zeros on B and C:** where nothing auto-accepts, zero only means nothing slipped past review. Gemini's own accuracy is the extraction table: F1 of 100 % on A, 86 % on B and 93 % on C. The results file says this plainly.
- **3.8 Flash comparison:** not reported, because the free tier's daily quota ran out. It can rerun after the reset (about 08:05 UTC).

**The first run caught a real bug, now fixed:** on photos of reports, the app showed the OCR's reading of the unit ahead of Gemini's. The OCR read "g/dL" as "7p/6", so a value someone verified could reach a doctor as "14.2 7p/6". Photos now show Gemini's unit, with the OCR text kept as evidence for the reviewer (decision 061). The same run exposed bugs in my own scoring code:
- the simulated reviewer never checked units;
- recall came out at 103 %;
- the stand-in reader in the tests cited the wrong word when two rows share a value.

All of these are fixed, each with a test written first. The backend suite passed (330 tests, 1 skipped) just before a final one-line fix to the eval runner, whose own tests pass.

One web test, the Timeline's "groups points by analyte", failed once and passed on the rerun. It's timing-sensitive and wasn't touched by this change, so I've noted it rather than fixed it.

When the review comes back, I'll fix what it finds, merge step 4 into `main` locally and start planning step 5.

**🤖 Claude — 2026-12-17 20:07**

The review found a critical problem, and I agree with it. The "20 of 20 faults caught" headline is wrong:
- After the first fault, my harness had the simulated reviewer correct it.
- That correction revoked the layout's trust, so faults 2–20 were tested on an untrusted layout. Everything goes to review there anyway.
- Only 1 of the 20 was a real test.

I'm fixing the harness, rerunning the fault injection (no Gemini quota needed), and publishing whatever escapes. Then the other findings.

**🤖 Claude — 2026-12-17 20:07**

Starting with the duplicates finding (I3), because its cause may be a pipeline bug rather than a harness bug. The eval database from the last run is still there.

**🤖 Claude — 2026-12-17 20:08**

Writing the failing tests for C1, I1, I2 and I3 first.

**🤖 Claude — 2026-12-17 20:10**

All five fail for the expected reasons. The fault test reproduces C1: a fault ran on an untrusted layout. Implementing the reviewer changes:

**🤖 Claude — 2026-12-17 20:10**

Now finding I1: an auto-accepted value is judged on what it was when routed.

**🤖 Claude — 2026-12-17 20:13**

All 30 eval tests pass. Now running just the fault injection, which needs no quota, to see the real numbers:

**🤖 Claude — 2026-12-17 20:15**

While that runs, I'm working on I4, the headline:

**🤖 Claude — 2026-12-17 20:17**

The new headline test passes. The older end-to-end test checks the old heading wording, so I'm updating it to the new heading:

**🤖 Claude — 2026-12-17 20:22**

While the UI test runs, I'm writing up the fault finding (decision 062) and the post-freeze caveat (I5).

**🤖 Claude — 2026-12-17 20:22**

RED as expected. Implementing the choice buttons:

**🤖 Claude — 2026-12-17 20:23**

UI: 40 of 40 tests pass and the typecheck is clean. Next, the full backend suite, then (only if it passes) the full evaluation rerun with real Gemini.

**🤖 Claude — 2026-12-17 20:23**

While that runs, I'm logging the review findings and my calls in the ledger:

**🤖 Claude — 2026-12-17 20:24**

All the review fixes are in. The backend suite is running, and the full evaluation rerun with real Gemini starts once it passes. When it's done, I'll publish the corrected results and merge.

The headline will change:
- **"20 of 20 faults caught" was wrong.** Only 1 of the 20 was really tested; the corrected harness shows 4 escapes. Each escape is a corruption both readers share that still looks like a normal value. The results will publish it as a known limit (decision 062), with a pixel-level third read noted as the fix for a later step.
- **The "≤ x %" bounds on reviewed values are gone.** The simulated reviewer knows the answers, so they meant little. The only bounded safety number is now auto-accepted values, counted per report.

The other fixes in this pass:
- **The 16 "duplicates" weren't a pipeline bug.** Those images print each test twice, in conventional and SI units, and the AI labels deliberately kept one line. My simulated reviewer had been "correcting" the SI line into a second copy. It now rejects such copies as "Duplicate row", as a careful person would.
- **The harness hid one kind of error.** If a review correction later sent an auto-accepted value back to review, the reviewer fixed it and the error was never scored. Auto-accepted values are now judged as they were routed.
- **A right number under the wrong test name** could be verified. That now needs a similar name.
- **On photos where the OCR and the model disagree on a unit,** Enter no longer accepts one of them by default. The reviewer has to pick "model" or "page text", or edit.

**🤖 Claude — 2026-12-17 21:10**

Suite: 336 passed, 1 skipped. The results are consistent with the fault preview. Updating the README and showcase notes to match, then committing:

**🤖 Claude — 2026-12-17 21:11**

The 3.8 Flash sample failed this time on a "high demand" 503, not the daily quota. Correcting that line, then merging into `main`:

**🤖 Claude — 2026-12-17 21:12**

Step 4 is merged into `main` (`6da5c4a`). Moving on to step 5: reading what the design says it covers.

---

## Part C — Wrong-Patient Two-Column Header Review Catch (Step 5)

**🤖 Claude — 2026-12-17 21:52**

Task 6 is committed (`8382ad2`). All six tasks of step 5 are now on the `step5/grouping` branch:
- **Backend tests:** 360 passed, 1 skipped.
- **Web UI tests:** 43 of 43 passed.
- **End-to-end:** all three browser flows passed, including the new grouping one.

Two things are now running in the background:
- **The full evaluation, rerunning with real Gemini.** It now includes the grouping check: two-report PDFs, resent and amended reports, reports sent as two files, and names that match no parent. A report assigned to the wrong parent must be 0.
- **An independent review of the whole step 5 branch** on a fresh model. It's looking hardest at the risks: a report given to the wrong parent, a suppressed duplicate hiding a real value, locking problems under concurrent review, and code that still assumes one report per file.

When both finish, I'll publish the results, fix what the review finds (each fix with a test that failed first), merge into `main`, and move on to step 6.

**🤖 Claude — 2026-12-17 21:59**

The review found two safety gaps in step 5, so I'm not merging yet. A misread name could be matched on the wrong line, and with no name read, two parents' same-day reports could suppress each other's values. Starting the fix pass with the wrong-parent tests:

**🤖 Claude — 2026-12-17 21:59**

All five reviewer scenarios reproduce. Rewriting the patient-line check so the name must be the whole patient field:

**🤖 Claude — 2026-12-17 22:00**

Now the suppression fixes (C2, I1, I2, I3). Reading the current linking code:

**🤖 Claude — 2026-12-17 22:01**

Updating the routing gate and the amendment retirement for repeated labels. Also, a page that shows only the letterhead now continues the previous report instead of starting a new one:

**🤖 Claude — 2026-12-17 22:01**

Writing the failing tests for this batch:

**🤖 Claude — 2026-12-17 22:02**

Two of these already pass because I changed `group.py` before writing them. To confirm they'd catch the bugs, I'm running them against the committed `group.py`:

**🤖 Claude — 2026-12-17 22:03**

Both fail against the old code, so they're real tests. Now implementing the rest. First, why the repeated-label test still fails:

**🤖 Claude — 2026-12-17 22:03**

The amendment isn't detected when the only change is in a repeated label. A changed repeated test should still make the report an amendment; those values just never get suppressed by name. Fixing:

**🤖 Claude — 2026-12-17 22:04**

The repeated-label test passes now. Next: trust exclusion, the parent-change and rejection un-suppression, the "regrouped" always-review flag, and the merge fixes:

**🤖 Claude — 2026-12-17 22:05**

70 pass. One small correction to the merge: the recomputed signature must also follow the "identity unknown → no signature" rule:

**🤖 Claude — 2026-12-17 22:06**

Now I7: wrong parents must count in the main evaluation, not only in the grouping check. Test first:

**🤖 Claude — 2026-12-17 22:07**

All 33 eval tests pass. Correcting decisions 063 and 065, which the review showed overstated things:

**🤖 Claude — 2026-12-17 22:07**

The background evaluation is still running on code that predates these fixes. Its results would be thrown away, so I'm stopping it to save Gemini quota and will rerun after the fixes:

**🤖 Claude — 2026-12-17 22:07**

Stopped. Recording the fix pass in the ledger, then running lint and both full suites:

**🤖 Claude — 2026-12-17 22:07**

The remaining lint findings are older ones in code I didn't touch here. Running both full suites, the browser tests included:

**🤖 Claude — 2026-12-17 22:08**

The independent review of step 5 found two serious safety gaps, so I held back the merge and fixed them first. Every fix has a test that failed before the change and passes after. The full backend and UI suites are running now, and step 5 isn't merged into `main` yet.

**The two serious gaps:**
- **Wrong parent:** any line containing "Name" counted as the patient line. "Patient Name: Anita Rao · Ref. By: Dr. Ramesh Kumar" could put the report under Ramesh Kumar, and so could "B/O Sushila Devi" (a newborn's report) or "Master Ramesh Kumar" (a grandchild). Now the name must be the whole patient field, ending at the next label. A child's name never matches either parent.
- **Hidden values:** when no names were read, a mother's and father's same-day reports from one lab could be taken for copies of each other, hiding real values. Now nothing is linked or suppressed unless the lab, date and parent are all known.

**Other fixes in this pass:**
- **Tests printed twice** (fasting and PP glucose both labelled "Glucose") are no longer treated as one row, and are never hidden.
- **Hidden values come back** if a report's parent changes or the original value is rejected. A re-sent report is no longer hidden if everything in the original was rejected.
- **Values moved by a merge or a parent change** always wait for a person, even on a trusted layout.
- **Merging two reports** no longer leaves other questions pointing at the report that was removed.
- **Copies and amendments** no longer count towards a layout earning trust.
- **The evaluation** now counts any value shown under the wrong parent as a critical error in every slice, not only in the stand-in grouping check, and reviews every report in a file.
- **Decisions 063 and 065** overstated what the code did. They're rewritten, with notes on what the review found.

I stopped the evaluation run that was in progress because it was testing the code before these fixes. Its numbers would have been misleading, and it was using Gemini quota.

Two calls of mine are recorded in the ledger:
- The fix that stops a duplicate closing an unreadable extra page's review item has no dedicated test, because it would need a new fixture. It's a one-line filter.
- On a merge, only the values that moved go back to review, not the kept report's.

Six smaller points are deferred and listed there too.

When the suites pass, I'll commit, rerun the full evaluation with real Gemini, publish the step 5 results and merge into `main`.

**🤖 Claude — 2026-12-17 22:12**

Backend: 375 passed, 1 skipped. UI: 43 of 43. Committing the fix pass and rerunning the full evaluation:

**🤖 Claude — 2026-12-17 22:12**

The step 5 fixes are committed on the `step5/grouping` branch. The full backend suite and the web UI tests all pass: backend 375 passed and 1 skipped, UI 43 of 43.

The full evaluation is now rerunning with real Gemini on the fixed code. It covers slices A, B and C, the grouping check, fault injection and the 3.8 Flash sample. Wrong parents now count as critical errors in every slice.

When it finishes, I'll check the numbers, publish them in `eval/RESULTS.md` and the README, and merge step 5 into `main`. Step 6 comes after that.

**🤖 Claude — 2026-12-17 22:17**

It's 22:17 UTC, so the quota resets in about 10 hours. Meanwhile, the evaluation command shouldn't overwrite good results with an incomplete run. Test first:

**🤖 Claude — 2026-12-17 22:18**

Passes. Ignoring the partial files in git, and adding the grouping section to the published results, clearly labelled as coming from a different run:

**🤖 Claude — 2026-12-17 22:18**

Updating the README and showcase notes for step 5, then merging into `main`:

**🤖 Claude — 2026-12-17 22:18**

Step 5 is merged into `main` (`898e075`). I'm setting a background timer for just after the 08:05 UTC quota reset, to rerun slices A–C on the step 5 code:
