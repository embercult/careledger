# Session Excerpt 3: Domain Vocabulary Refactor & Six-Domain Grilling

**Tool:** Claude Code Desktop (`mattpocock-skills:domain-modeling` & `mattpocock-skills:grilling`)  
**Session:** `59a7c73a-9776-4106-8b5b-959b3c664539` (2026-12-18 16:30 – 18:01 UTC)  
**What this shows:** Auditing terminology drift across backend, UI, and docs; locking down the 69-term canonical glossary in `CONTEXT.md` enforced programmatically by `tests/test_vocabulary.py`; and running structured grilling across privacy, trust/routing, grouping, runtime, evaluation, and pitch (`docs/grills/`).

---
## 🧑 User — 2026-12-18 16:30

<command-message>mattpocock-skills:grill-with-docs</command-message>
<command-name>/mattpocock-skills:grill-with-docs</command-name>

**🤖 Claude — 2026-12-18 16:31**

(The test suites are still running in the background. The push to `embercult/careledger` happens after they pass, independent of this.)

I'm grilling CareLedger's **domain language** before it goes public. Here's what I found:
- **No glossary:** there's no `CONTEXT.md`.
- **Competing names:** the same ideas go by several names across code, UI and docs:
  - **The extracted number:** `fact` (381× in code), `value` (UI, README) and `result`.
  - **Whose report it is:** `patient` (code) and `parent` (UI).
  - **A value accepted without a person:** `auto_accepted` (code) and "auto-checked" (UI).
  - **A value a person confirmed:** `verified` and "approved".
  - **The person using the app:** "family member", "reviewer", "caregiver" and "sibling".

The video and README will use these words on camera, so they should be settled. Round 1 holds the questions that don't depend on each other:

❓ **Q1** - **Where the glossary and decisions live**: The skill's convention is a root `CONTEXT.md` (glossary only) plus `docs/adr/` (one file per decision). This repo already has 69 numbered decisions in one file, `docs/decisions/README.md`, which the README and showcase notes link to.

➡️ Add a root `CONTEXT.md` for the glossary only, and keep `docs/decisions/README.md` as the decision log. Don't split it into `docs/adr/`, because 69 links point at it.

---

❓ **Q2** - **What do we call one extracted number?** For example, "Haemoglobin 12.4 g/dL on the 12 Aug report". Candidates:
- **Value:** what the UI ("Extracted value"), the README and the core promise ("every number shown…") already say.
- **Result:** what a lab or doctor would say ("test result").
- **Fact:** the code's name, which means nothing to a family member.

➡️ **Value** in all prose, UI and video. `fact` stays only as the code and table name, listed under _Avoid_ in the glossary. Renaming 381 code references isn't worth it.

---

❓ **Q3** - **Whose report is it: Patient or Parent?** The code says `patient`; the UI asks "Whose report is this?" and says "parent". The product is "for parents' reports", but nothing in the model is specific to parents. A grandparent or a spouse works the same way.

➡️ **Patient** is the domain term: the person the reports are about. "Parent" is only copy in the UI and story. The glossary says that so the two don't drift further apart.

---

❓ **Q4** - **Who uses the app?** Docs say "caregiver", the UI says "family member", review code says "reviewer", and the seed users are "Viplav" and "Sibling". Is the reviewer a separate person, or a role any family member plays when checking values?

➡️ One person-term, **Caregiver**: a family member who sends reports and checks values. **Review** is something a caregiver does, not a separate role, since there are no permissions that differ between users.

---

❓ **Q5** - **Document vs Report**: After step 5, a **Document** is one received file (an upload, or one WhatsApp message's file) and may hold several reports. A **Report** is one lab report identified by its header (lab, collection date, patient) and may span pages of several documents. Is that the line you want people to hear, including in the Inbox (which lists documents)?

➡️ Yes, exactly that. The Inbox lists **documents**; review, the timeline and the brief are about **reports**.

---

❓ **Q6** - **The two ways a value becomes trusted**: The code uses `auto_accepted` and `verified`; the UI says "auto-checked", "matches the page" and "checked by a family member"; docs also say "approved".

➡️ Two canonical terms:
- **Auto-checked:** every gate passed, no person looked. It shows on the timeline, labelled, and never in the brief.
- **Verified:** a caregiver confirmed it against the highlighted page.

_Avoid_ "approved" and "auto-accepted" in prose.

---

❓ **Q7** - **"Read A" and "Read B"**: These are opaque labels, and they appear in RESULTS.md and will appear on camera. Read A is Gemini reading the page; Read B is the rule-based table parser that cross-checks it.

➡️ **Model read** and **Table read** in prose and the video, with "read A/B" kept as code names under _Avoid_.

**🤖 Claude — 2026-12-18 16:33**

The suites finished. Checking the results, and if they pass, merging and pushing as agreed:

**🤖 Claude — 2026-12-18 16:33**

Four OCR tests fail, all with `cv2` missing functions. They passed before I added the runtime dependencies, so that change probably disturbed OpenCV. Checking what's installed:

**🤖 Claude — 2026-12-18 16:34**

The OCR tests pass again, and the other 420 already passed in the full run. Merging into `main` and pushing it to `embercult/careledger`:

**🤖 Claude — 2026-12-18 16:34**

`main` is now pushed to https://github.com/embercult/careledger, the default branch. I pushed only `main`; the step branches stayed local.

Before pushing, the full run showed 4 failing OCR tests. The cause was in my local Python environment, not the code. Yesterday's dependency change uninstalled an optional OpenCV package, and that deleted files the OCR library shares with it. I reinstalled it and the OCR tests pass again. The other 420 backend tests and all 44 UI tests passed. The Docker image doesn't have this problem.

The seven glossary questions above are still open, Q1–Q7. Answer them by number, or say "all as recommended". I'll write `CONTEXT.md` as each term is settled.

---
## 🧑 User — 2026-12-18 16:36

all as recommended

**🤖 Claude — 2026-12-18 16:36**

Writing `CONTEXT.md` with the seven settled terms. Checking the glossary format the skill uses first:

**🤖 Claude — 2026-12-18 16:37**

`CONTEXT.md` is written with the seven settled terms. Those answers open the next branches. Where a question depends on something I checked in the code, I say so.

❓ **Q8** - **Gates and reasons for review**: The code has 13 **gates** (grounded, table read agrees, unit valid, layout trusted…) that all must pass to auto-check a value. It also has four **always-review** conditions (photo page, abnormal, "less than" or word results, low OCR confidence) that send a value to a caregiver even when every gate passes. The UI merges both into one list, "Why this needs your review".

➡️ **Gate** is one automatic check a value must pass to be auto-checked. **Review reason** is anything that puts a value in front of a caregiver: a failed gate or an always-review condition. "Always-review" stays a code name.

---

❓ **Q9** - **Correcting a value**: When a caregiver edits a value, the code keeps the old row as `superseded` and makes a new row that is `verified` and remembers it was corrected. Is a corrected value just **Verified**, or does it get its own name?

➡️ The act is a **Correction**, and the corrected value is **Verified**. "Superseded" stays a code name. A correction also revokes the layout's trust, which the Layout term will say.

---

❓ **Q10** - **Rejecting a value**: A caregiver can reject a value with a reason: "not a test result", "duplicate row", "unreadable" or "other". It then never shows anywhere.

➡️ **Rejected**: a value a caregiver ruled out as not a real result on the page. Like a correction, it revokes the layout's trust.

---

❓ **Q11** - **"Duplicate" means two different things**: At report level, the same report received again (a second file) has its values hidden and linked to the first. At value level, "Duplicate row" is a reject reason, e.g. the S.I.-unit line of a test already shown. One word for two scales will confuse the video. A third neighbour is the **amendment**: the same lab, date and patient with some values changed.

➡️ **Resent report**: the same report received again, so its values aren't shown twice. **Amendment**: a report that changes some values of an earlier one; its changed values go to review and replace the old ones once verified. Keep "duplicate row" only as the reject reason's wording. _Avoid_ "duplicate" and "suppressed" for reports.

---

❓ **Q12** - **Layout and trust**: The code fingerprints a lab's report format from its lab name, header words and column positions. After 3 reports on it are fully verified with no corrections, it becomes trusted; one correction or rejection revokes that.

➡️ **Layout** is one lab's report format. A **Trusted layout** is a layout whose values may be auto-checked, earned by 3 clean verified reports and lost at the first correction or rejection. (Photos never auto-check, whatever the layout.)

---

❓ **Q13** - **Brief and Timeline**: The UI has a per-patient **Timeline** (verified and auto-checked values, auto-checked ones labelled) and a printable **Doctor brief** (verified values only). The code and UI sometimes shorten it to just "brief".

➡️ **Timeline**: a patient's values over time, auto-checked ones labelled. **Doctor brief**: verified values only, the one thing meant to be shown to a doctor. _Avoid_ plain "brief" in prose.

---

❓ **Q14** - **What's in the review queue**: The queue holds three kinds of items:
- values to check;
- **questions**, which are "whose report is this?" and "same report?";
- **page items**, for a page the model couldn't read, which a caregiver dismisses after looking.

➡️ **Review queue**: everything waiting for a caregiver. **Question**: a decision about a report rather than a value, which only a caregiver can answer. Page items fold into "Unreadable page".

---

❓ **Q15** - **Approved source**: Only three kinds of document ever reach the model:
- synthetic reports with a valid signed test code;
- public-dataset images whose privacy check is recorded;
- the nine committed demo PDFs, approved by their exact bytes.

Everything else is refused. That's the project's privacy rule, so it deserves a precise name.

➡️ **Approved source**: a document the guard lets through to the model. _Avoid_ "valid file" and "allowed file". Real family reports are never an approved source in this build.

---

❓ **Q16** - **The person on a WhatsApp phone**: Allowed WhatsApp numbers are labelled like "Mum". Suppose Mum forwards her own report from her own phone. She's then the patient and the sender, but she may never open the app to check values, so by Q4 she isn't a caregiver.

➡️ **Family phone**: a phone number allowed to send documents. Its owner may be a patient or a caregiver. _Avoid_ "allowed sender" in prose.

---
## 🧑 User — 2026-12-18 16:39

all as recommended

**🤖 Claude — 2026-12-18 16:40**

Adding Q8–Q16 to `CONTEXT.md`:

**🤖 Claude — 2026-12-18 16:40**

`CONTEXT.md` now holds all 16 settled terms. Round 3 is what's left. These are the words of the core promise and the result screens, which the earlier answers made it possible to define:

❓ **Q17** - **The core promise's "traces back to a highlighted spot"**: In the code a value is **grounded** when the words it cites for the test name, number and unit exist on the page, say exactly that, and sit on the same row, checked along the photo's tilt. That's the mechanism behind the promise, and the review screen highlights exactly those words.

➡️ **Grounded**: a value whose test name, number and unit are words printed on the same row of the page. _Avoid_ "provenance" and "traced" in prose; "the highlighted spot" is how the UI shows a grounded value.

---

❓ **Q18** - **Test vs analyte**: The code says `analyte` (with LOINC codes and an analyte table); the UI and labs say "test" ("Haemoglobin", "TSH"). A lab may print the same test as "Hb", "Haemoglobin" or "HEMOGLOBIN (Hb)", and all of them are one test on the timeline.

➡️ **Test**: one thing a lab measures, whatever name a lab prints for it, e.g. Haemoglobin. _Avoid_ "analyte" (code), "parameter" and "investigation" (lab wording).

---

❓ **Q19** - **Abnormal**: A value is abnormal if it's outside the printed reference range or the lab flagged it (H/L, ↑, \*), according to either the model read or the table read. Abnormal values always need a caregiver.

➡️ **Abnormal**: a value outside its printed reference range or flagged by the lab, by either read. **Reference range** is the lab's printed normal range for that test. _Avoid_ "out of range" and "high/low" as nouns.

---

❓ **Q20** - **Which date a value belongs to**: Reports print a collection date (sample taken) and a report date (printed later). The code dates values on the timeline by **collection date**, and it's also part of a report's identity.

➡️ **Collection date**: the day the sample was taken, and the date a value belongs to. **Report date** is when the lab printed it, used only to sanity-check dates.

---

❓ **Q21** - **Synthetic report and test code**: The generator makes fictional reports with a SYNTHETIC watermark and a signed QR on every page. That QR is what makes them an approved source.

➡️ **Synthetic report**: a fictional lab report generated for testing, watermarked and signed. **Test code**: the signed QR on each of its pages. _Avoid_ "QR" in user-facing prose (the Inbox already says "no readable CareLedger test code").

---
## 🧑 User — 2026-12-18 16:41

all as recommended

**🤖 Claude — 2026-12-18 16:41**

Adding Q17–Q21:

**🤖 Claude — 2026-12-18 16:41**

`CONTEXT.md` now has 31 terms. The tree has one branch left. Settling words doesn't change what's already written, and I found about 50 uses of avoided terms in the README and UI copy. For example:
- the README's results table says "Auto-accepted" and "read B never agreed";
- its status line still says Docker is "not yet run", which is now only half true.

❓ **Q22** - **Bringing existing prose in line**: There are four kinds of writing, each with a different cost of changing:
- (a) **README and UI copy**, which Damco and the video will show.
- (b) **The eval report generator**, which writes "Auto-accepted values", "Read A/B agreement" and "shown facts" into `eval/RESULTS.md`.
- (c) **Code names** (`facts`, `analyte_key`, `read_a`, `auto_accepted`): hundreds of references, plus the database schema and the API types.
- (d) **The decision log**, which records what was decided in the words used at the time.

➡️ Update (a) and (b) to the glossary, and regenerate RESULTS.md the next time the eval runs. Leave (c) as is; the glossary's _Avoid_ lines already map each code name to its term. Leave (d) as history, adding one line at its top pointing to `CONTEXT.md` for current terms.

Once you answer this, every branch has been visited. Then I'll check with you that we've reached a shared understanding before changing any README, UI or report text.

---
## 🧑 User — 2026-12-18 16:42

do all a b c and d lets do this in the proper manner

**🤖 Claude — 2026-12-18 16:43**

Doing all four properly means real renames in code, the database and the API, not only prose. That opens new decisions about what the code names become. Some obvious choices clash with SQL or pytest, so I'm sizing it first:

**🤖 Claude — 2026-12-18 16:43**

That's about 1,200 references in Python, 130 in the UI, plus the database. Doing (c) properly needs a few naming decisions first, because some glossary words make bad code names. These are the next round, plus one clarification on (d):

❓ **Q23** - **The code name for a Value**: `values` can't be the table name: `VALUES` is an SQL keyword, and `value` already names fields like `value_raw` and `value_num`, so `value.value_raw` reads badly. Options:
- **(a)** table `report_values`, Python/TS `ReportValue`, ids `value_id`, API `/api/values/{value_id}/verify`;
- **(b)** keep the table `facts` and rename only the API and UI;
- **(c)** `results` (but the glossary avoids that word).

➡️ **(a)**: the table is `report_values`, identifiers use `value`/`value_id` wherever they don't clash, and the class is `ReportValue`.

---

❓ **Q24** - **Status names in the database**: Statuses are a Postgres enum. Proposed renames:
- `auto_accepted` → `auto_checked`;
- `suppressed_duplicate` → `resent` (a value hidden because its report was resent, or unchanged in an amendment);
- `superseded` → `replaced` (the old row behind a correction).

`needs_review`, `verified` and `rejected` stay.

➡️ Yes to all three. The migration renames enum values in place (`ALTER TYPE … RENAME VALUE`), so existing rows convert without a rewrite.

---

❓ **Q25** - **The code name for a Test**: `test` is a hazard in Python code. pytest collects any class named `Test…` and any `test_…` function, and `tests.csv` next to `tests/` reads as test fixtures. `analyte` appears 221 times.

➡️ **`lab_test`** everywhere in code: `lab_test_key`, `LabTest`, `data/lab_tests.csv`. The glossary term stays **Test**, with `lab_test` noted as its code name.

---

❓ **Q26** - **Reads and the cached answers**: `read_a`/`read_b` become `model_read`/`table_read` (modules, JSON columns and the gate `table_read_agrees`). The Gemini cache and the demo-pack keys include the string `"read_a/1"`, so renaming it to `"model_read/1"` makes every cached answer a miss. That costs nothing today: the pack isn't recorded yet, and the eval uses fresh databases.

➡️ Rename it to `"model_read/1"` now, before the pack is recorded, so nothing recorded ever carries the old name.

---

❓ **Q27** - **The other code names**:
- `review_items` → `review_queue`;
- the item kind `page` → `unreadable_page`;
- `allowed_senders` → `family_phones`;
- `documents.sender` and the inbox/outbox phone columns → `family_phone`;
- `reviewer` (simulated reviewer, eval) → `caregiver`;
- `patient` stays, since it's already the glossary term.

Gate keys stored in each value's JSON (`read_b_agrees` …) are rewritten by the migration.

➡️ Yes to all.

---

❓ **Q28** - **What "do (d)" means for the decision log**: Two readings:
- **(i)** rewrite all 69 decisions in the new terms (keeping numbers, dates and substance), plus a line at the top that the wording was updated to `CONTEXT.md` on 2026-12-18;
- **(ii)** leave the old wording as history, with just that top line.

➡️ **(i)**, since you want it done properly: one consistent vocabulary across the repo Damco reads. The git history still holds the original wording, and the top line says so.

---

❓ **Q29** - **How it's carried out**: A rename this wide touches the schema, API, UI, tests, eval and docs at once.

➡️ As a planned step on its own branch:
- a written plan;
- **migration 0008**, which renames tables, columns and enum values and rewrites the stored gate keys, tested by migrating a database that holds step-7 data;
- regenerated API types;
- a fully green suite after each slice: database and code first, then API and UI, then the docs;
- an independent review;
- then merge and push.

`eval/RESULTS.md` is regenerated by the next real eval run, not hand-edited.

---
## 🧑 User — 2026-12-18 16:43

all as recommended

**🤖 Claude — 2026-12-18 16:44**

Every branch of the tree has now been visited. Here's the shared understanding to confirm before I change anything:

**Vocabulary.** `CONTEXT.md` holds 31 terms. Among them: Patient, Caregiver, Family phone, Document, Report, Value, Test, Model read, Table read, Grounded, Gate, Review reason, Auto-checked, Verified, Correction, Rejected, Resent report, Amendment, Trusted layout, Review queue, Question, Timeline and Doctor brief.

**The rename, done as a planned step on its own branch.** Note: the `CONTEXT.md` lines that call `fact`, `read A` and `analyte` "the code's name" will be updated once the code no longer uses them.

| Today | Becomes |
|---|---|
| table `facts`, `fact_id`, `Fact…` | `report_values`, `value_id`, `ReportValue` |
| statuses `auto_accepted` / `suppressed_duplicate` / `superseded` | `auto_checked` / `resent` / `replaced` |
| `analyte`, `analytes.csv` | `lab_test`, `lab_tests.csv` |
| `read_a` / `read_b`, gate `read_b_agrees`, `"read_a/1"` | `model_read` / `table_read`, `table_read_agrees`, `"model_read/1"` |
| `review_items`, kind `page` | `review_queue`, `unreadable_page` |
| `allowed_senders`, `sender` | `family_phones`, `family_phone` |
| eval `reviewer` | `caregiver` |

- **Migration 0008:** renames the tables, columns and enum values in place and rewrites stored gate keys. It's tested on a database holding step-7 data.
- **Code and UI:** the API paths become `/api/values/…` and the types are regenerated. README, UI copy and the eval report's wording follow the glossary.
- **Decision log:** all 69 entries are reworded in the new terms (numbers, dates and substance unchanged), with a note at the top. A new decision, 070, records the vocabulary itself.
- **Order of work:** a written plan, then slices (database and code, then API and UI, then docs), with the full suite green after each. Then an independent review, merge and push. `eval/RESULTS.md` is regenerated by the next real eval run.

**Left unchanged on purpose:** `patient` in code, and Git history, which keeps the original wording.

Is that the shared understanding, so I can start with the plan?

---
## 🧑 User — 2026-12-18 16:45

yes start with the plan

**🤖 Claude — 2026-12-18 16:45**

Starting the plan. First, which files each area touches, and one constraint I need to check: the audit log is append-only and hash-chained, so its old entries can't be renamed.

**🤖 Claude — 2026-12-18 16:46**

The plan is written and committed on a new branch, `step9/vocabulary`, together with the glossary. You can read it in [the step 9 plan](docs/superpowers/plans/2026-12-19-careledger-step9-vocabulary.md). Nothing has been renamed or pushed yet.

It's seven tasks:
1. **Migration 0008 and the schema.** A test first migrates a database holding real step-7 data and checks nothing is lost, including the downgrade path.
2. **Python:** pipeline, routing, review and data.
3. **The evaluation:** its "reviewer" becomes "caregiver", and the report's wording follows the glossary.
4. **API and UI:** `/api/facts` becomes `/api/values`, `FactPanel` becomes `ValuePanel`, and the copy follows the glossary.
5. **A guard test** that fails if any old name creeps back into code, tests or the README, plus README and notes updates.
6. **The decision log** reworded in the new terms, plus decision 070 for the vocabulary itself.
7. **Verify, review, merge:** full suite, browser tests, a Docker build with one real upload, an independent review, then merge and push.

Two things the plan deliberately keeps:
- **Old audit-log entries keep their old names** (`fact.verified` and so on). The log is append-only and hash-chained by design, so rewriting it would break the tamper check. New events use the new names, and the trace view will show both.
- **`patient`** stays, since it's already the glossary term.

Renaming the model-read schema id (`"read_a/1"` → `"model_read/1"`) empties the Gemini cache. That costs nothing now, because the demo pack isn't recorded yet. Recording it after the rename means it never carries the old name.

---
## 🧑 User — 2026-12-18 16:49

<!-- reply 1 -->
> The 26 audit action names and the fact: entity references are already written into the hash-chained log, which can't be edited, so new events will use the new names while old ones keep theirs.

this project is not live yet you can do anything you want

start with all

**🤖 Claude — 2026-12-18 16:49**

Understood: nothing is live, so the old audit names don't need to survive either. The migration will rename those too and recompute the hash chain, so `verify_chain` stays valid. Checking how the chain and its anchor are computed before I change the plan:

**🤖 Claude — 2026-12-18 16:50**

Now the full list of database objects to rename (indexes, constraints, enums), from the frozen migrations:

**🤖 Claude — 2026-12-18 16:51**

RED as expected. Writing migration 0008:

**🤖 Claude — 2026-12-18 16:52**

Now the ordered rename rules, run over `careledger/` and `tests/`. Migrations, `spike/` and the migration test are left alone on purpose:

**🤖 Claude — 2026-12-18 16:52**

The second pass still changed 3 files, so some rule isn't idempotent. Checking which ones before going further:

**🤖 Claude — 2026-12-18 16:52**

Stable now, with no doubled names. Index names didn't match the word-boundary rules, so `schema.py` needs two by hand. Checking the schema against the migration:

**🤖 Claude — 2026-12-18 16:52**

The enum line for queue kinds came out wrong: `"fact"` became `"report_value"` where it should be `"value"`, and `"page"` should be `"unreadable_page"`. Fixing it and finding the index declarations:

**🤖 Claude — 2026-12-18 16:52**

Fixing the last `"page"` kind in a test, and checking the code for any I missed:

**🤖 Claude — 2026-12-18 16:53**

Clean. Running the full backend suite to see what the rename broke:

**🤖 Claude — 2026-12-18 16:56**

Only four words weren't reads: `read_bytes`, `read_barcodes` (both fixed already), `_read_anchor`, and `read_as_a_unit`. The gate key took a hit on the second pass. Fixing all three:

**🤖 Claude — 2026-12-18 16:56**

All read names are correct now, apart from one test name. Fixing it and rerunning the suite:

**🤖 Claude — 2026-12-18 16:58**

While the suite runs, here's where I'd grill next. They're ranked by how much each would sharpen what Damco sees, plus where the language is still fuzzy in the code.

1. **Evaluation and safety claims.** This is the strongest candidate. The headline numbers rest on words that aren't pinned down yet:
   - "critical error", "shown", "review load";
   - the fault outcomes "caught / escaped / harmless / not tested";
   - "held-out", "slice", and "labelled by an AI".

   These will be said on camera and judged under "self-awareness". A grill would settle what each claim means, what it doesn't, and whether the numbers say what we think.
2. **Report identity and grouping.** What makes two reports "the same report" and two values "the same test" (same lab, date, patient; repeated tests; S.I.-unit lines; cumulative tables). Who a report belongs to when the name is unread or ambiguous. This branch had two critical review findings, so the rules deserve plain-language definitions.
3. **Privacy and real family data.** Today it's "approved sources only". What happens the day you want to use your parents' real reports? That covers phone numbers stored in plain text, erasure, a retention-safe model, consent, and who can see what. It feeds the design's threat-model section and is a likely interview question.
4. **Trust and routing policy.** These are decisions rather than terms:
   - why 3 clean reports earn trust;
   - what counts as "clean";
   - whether a rejection should revoke trust as hard as a correction;
   - whether abnormal values should ever auto-check.
5. **The pitch itself.** The problem statement, your personal story (still an open item), and the "what's broken" list for the video.

One caution on timing: the rename I'm running edits `CONTEXT.md` again in Task 5, and a grill writes to `CONTEXT.md` as terms settle. Running both at once in parallel sessions would collide on that file. Either run the grill here after the rename lands, or run it now in another session and have it hold its glossary edits until this branch is merged.

I'd start with **evaluation and safety claims**: it's the most visible part of the submission, and its words were never put through the glossary.

**🤖 Claude — 2026-12-18 17:00**

Only that one annotation was hit. Fixing it, then running the review and API tests:

**🤖 Claude — 2026-12-18 17:01**

It passes now and fails on the old code. Moving on to Task 3, the evaluation's own wording. Listing the report text and file names that still use old terms:

**🤖 Claude — 2026-12-18 17:01**

Running the fast backend suite before committing Tasks 1–3:

**🤖 Claude — 2026-12-18 17:05**

419 pass. The one failure is the API contract, which Task 4 regenerates together with the UI types. Committing Tasks 1–3 so far:

**🤖 Claude — 2026-12-18 17:06**

Git refused that `add` because of a path that no longer exists, so the commit may hold only the earlier staged moves. Checking:

**🤖 Claude — 2026-12-18 17:06**

As suspected: the commit holds only the file moves. Amending it with the actual changes, since it hasn't been pushed:

**🤖 Claude — 2026-12-18 17:06**

Task 4: the API and UI. Regenerating the OpenAPI schema and TypeScript types, then checking which TypeScript names to change:

**🤖 Claude — 2026-12-18 17:06**

One mismatch: the panel's prop type became `report_value` while its usage became `reportValue`. Props use camelCase in this UI, so `reportValue` it is. Fixing, then typecheck and tests:

**🤖 Claude — 2026-12-18 17:07**

The typecheck passes. Three UI tests fail because their mock server still listens on literal paths like `/api/facts/f1/verify`. My rule only matched the templated form. Fixing those paths:

**🤖 Claude — 2026-12-18 17:08**

The generic rule had turned those paths into `/api/reportValues/…`. Fixing:

**🤖 Claude — 2026-12-18 17:18**

Many failures this time, and the run is slow, which suggests something hangs or times out. I'll wait for it to finish rather than start a second run on the shared test database.

---
## 🧑 User — 2026-12-18 17:21

are you sure its working, it feels stuck

**🤖 Claude — 2026-12-18 17:21**

You're right: it's stuck. The log hasn't grown, and the test process's CPU time hasn't moved in 20 seconds, so it's blocked on something, probably a database lock. Stopping it:

**🤖 Claude — 2026-12-18 17:21**

Everything is stopped. To find which test hangs, I'm running the suite one folder at a time, each with a hard 2-minute limit, starting with the folder that failed first:

**🤖 Claude — 2026-12-18 17:22**

All 13 restored. Now the suite one folder at a time, each with a hard time limit, so a hang shows exactly where it is:

**🤖 Claude — 2026-12-18 17:26**

No hang this time, and those six folders all pass. The stall came from the broken table name. Now the remaining folders and top-level tests, with the same time limits:

**🤖 Claude — 2026-12-18 17:27**

Everything passes: 420 fast tests, plus 1 skipped. Now the UI suite and the slow browser tests, each with a time limit:

**🤖 Claude — 2026-12-18 17:28**

Task 5: a guard test that fails if any old name creeps back. It scans the code, UI, tests and README, with an explicit allow-list (the frozen migrations, the migration test, and the throwaway spike):

**🤖 Claude — 2026-12-18 17:29**

That stash was a no-op (nothing tracked had changed), so both lists show the current state. To see which of the seven were unstyled before step 9, checking against `main`:

**🤖 Claude — 2026-12-18 17:29**

Now the other leftovers: one prose word in `review.py`, and an explicit marker for the deliberate old name in the cache-key test (so it isn't a silent exception):

**🤖 Claude — 2026-12-18 17:30**

Renaming that last test, then rewriting the README in the glossary's terms, with up-to-date facts:

**🤖 Claude — 2026-12-18 17:30**

The only hit is "model read alone", which is fine. Now `CONTEXT.md`: its "(the code's name)" notes are no longer true and shouldn't be in a glossary anyway, so they go. Then the showcase notes:

**🤖 Claude — 2026-12-18 17:32**

The function rename hadn't applied: my regex used `^` without multiline mode. The guard and the touched tests now pass (31). Committing Task 5:

**🤖 Claude — 2026-12-18 17:34**

The image builds from the renamed code. Starting the stack live (one real Gemini call) and pushing one synthetic report through it end to end:

**🤖 Claude — 2026-12-18 17:36**

Decision 042 (embedded Postgres) is the one that records the Docker engine not starting. Fixing that pointer and the two "parser" wordings:

**🤖 Claude — 2026-12-18 17:37**

The old stack is gone and the decision log no longer says "parser". Rerunning the end-to-end Docker check on a free port:

**🤖 Claude — 2026-12-18 17:38**

The decision 068 index row now says "written, then run", but its heading still says "not yet run". Making them match:

**🤖 Claude — 2026-12-18 17:38**

Ticking Docker off in the showcase notes, then committing Task 6:

**🤖 Claude — 2026-12-18 17:39**

Task 7: the full verification, folder by folder with time limits (so a hang shows where it is), plus the UI checks:

**🤖 Claude — 2026-12-18 17:45**

That one is consistent, not flaky. It started after my timeline class change. Checking what it expects:

**🤖 Claude — 2026-12-18 17:45**

The test selects `.labTest svg`, the old class name. Updating the selector:

**🤖 Claude — 2026-12-18 17:45**

The UI passes 44 of 44. Before the review, checking that the 109 lint findings aren't new in this branch:

**🤖 Claude — 2026-12-18 17:45**

No worse than `main`: 95 findings against 97 before, all older style issues. Committing the test fix, then the independent review of the whole step 9 branch:

**🤖 Claude — 2026-12-18 17:46**

Tasks 1–6 of the rename are done and committed on the `step9/vocabulary` branch, and the last step is in progress: an independent review of the whole branch, on a fresh model, is running now. Nothing has been pushed yet; merge and push come after the review.

What the branch does:
- **Database (migration 0008):** renames the tables, columns, statuses and queue kinds, rewrites the stored gate keys, and renames the old audit events too, then recomputes the hash chain. A test migrates real step-7 data up and back down and checks the chain both ways.
- **Code, API and UI:** all use the glossary's names. `/api/facts` is now `/api/values`, `FactPanel` is now `ValuePanel`, and the commands are `demo resent` and `whatsapp phones`.
- **Guard tests:** one fails if an old name reappears in code, UI, tests or the README. Another checks that every CSS class the UI uses actually has a style.
- **README, showcase notes and decision log:** all reworded to the glossary. A subagent reworded 33 decisions and I spot-checked them. Decision 070 records why the vocabulary went all the way to the database.
- **Docker:** now run for real. One synthetic report went through all four pipeline steps inside the containers, with one live Gemini call, ending with 8 values in the review queue.

Every test passes:
- backend: 422 fast tests, 1 skipped;
- 6 slow browser and OCR tests;
- UI: 44 of 44, and the typecheck.

Lint is no worse than `main`.

My rename made four mistakes, each caught by a test, the scan or the typecheck before anything was committed, and all fixed:
- **Over-matched words:** my substring rules mangled `read_bytes`, `_read_anchor` and one type annotation.
- **Table-name literal:** a prose rewrite turned the table name into `values`. That's why the suite stalled earlier, waiting on a table that doesn't exist.
- **API field names:** some API fields were wrongly camelCased in the UI, so the brief and trace screens no longer matched the API.
- **Unstyled screens:** CSS class names changed in the components but not the stylesheets, which left the review panel and timeline cards unstyled. No test caught that, hence the new class-name test.

One open question isn't settled yet; I'll bring it to you after the review. The database still has two `duplicate_of` columns:
- **Reports:** a resent report's link.
- **Documents:** the same file uploaded twice, a different idea that has no glossary term yet.

**🤖 Claude — 2026-12-18 17:46**

The review didn't run: the Fable model needs usage credits on your account. I'm rerunning it on Opus, the same model as this session. It still gets a fresh context, so it's still an independent read.

**🤖 Claude — 2026-12-18 17:46**

The independent review of the step 9 rename is running again, this time on Opus. The first attempt stopped straight away: Fable needs usage credits on your account. Everything else on the branch is done and tested, and nothing is merged or pushed yet. When the review finishes, I'll fix its findings with tests, merge into `main`, push, and then bring you the `duplicate_of` question.

**🤖 Claude — 2026-12-18 17:50**

The review found no correctness problems: the migration is one transaction, it round-trips, and behaviour is preserved. It did find honesty and vocabulary gaps. I'll fix the ones that are mine now. Three need a decision from you, which I'll ask at the end. First, the `reanchor` command the migration's docstring promises but that doesn't exist. Test first:

**🤖 Claude — 2026-12-18 17:52**

RED as expected. Updating the migration: more words in the audit rewrite (never in a caregiver's reject reason), the queue's reason column, and constraint and sequence names in both directions:

**🤖 Claude — 2026-12-18 17:53**

UI: 44 of 44. Checking that the guard test now flags only the words that wait on your decision, then committing this pass:

**🤖 Claude — 2026-12-18 17:58**

I've fixed the step 9 review findings that didn't need you, and committed them as `d765f48`. Nothing is merged or pushed yet. The rerun suites pass (backend folders and the UI, 44 of 44).

What changed:
- **`reanchor` command:** the migration told you to run `python -m careledger.audit reanchor`, which didn't exist. Now it does, and it refuses to re-anchor a broken chain.
- **Leftover old words, now renamed by the migration:**
  - in audit reasons and in the review queue's reasons, though never in a caregiver's own reject reason;
  - in constraint and sequence names such as `facts_pkey` and `review_items_id_seq`.
- **Guard test:** it now also catches parts of snake_case and CamelCase names. That turned up `ReadBRow`, `Sender` and about 15 test names, all renamed.
- **UI copy:** "Close this page", "Review reasons", and an accurate empty-timeline message.
- **Docs:** the dates (the work happened on the 18th), decisions 033, 065 and 068, and a note in the plan where your audit ruling overtook it.

The review was supposed to run on Fable, but your account has no Fable usage credits, so it ran on Opus.

Three names are still yours to decide. The guard test stays red on the first until you pick.

❓ **Q30** - **What to call a value hidden because it's already shown.** Two cases use the status `resent` today: the values of a resent report, and the unchanged values of an amendment. "Resent" is false for the second, and the code still says "suppress".
- (a) One status, **`already_shown`**, for both, and the code says "hide".
- (b) Keep `resent` and widen the glossary's definition.
- (c) Two statuses, `resent` and `unchanged_in_amendment`.

➡️ (a). Both are "a value not shown twice because the same value is already shown", which is one idea and should have one name. I'd add an **Already shown** term to the glossary.

---

❓ **Q31** - **The two `duplicate_of` columns**: These are different ideas.
- **Reports:** `reports.duplicate_of` links a resent report to the first one.
- **Documents:** `documents.duplicate_of` marks the identical file received twice. It's caught at intake by the file's bytes, and the glossary has no term for it.

➡️ `reports.resent_of`, and a new glossary term **Repeated file** ("the identical file received again; it is stored once and never read twice"), with the column `documents.repeat_of`.

---

❓ **Q32** - **Where a document came from.** My rename turned the old `sender` column into `family_phone`, but the demos, eval and seed write markers like `"demo"` and `"eval"` into it. Those aren't phone numbers, and the worker relies on `"demo"` to leave demo documents alone.

➡️ Put the origin in `channel`, which already says how a document arrived: `upload`, `whatsapp`, `demo`, `eval`, `seed`. `family_phone` then holds only real WhatsApp numbers, and I'd add **Channel** to the glossary.

---
