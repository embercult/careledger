# CareLedger

Turns a family's scattered lab reports into a trustworthy record: a model proposes values, code checks them against the page, and a caregiver confirms them. Decisions and their reasons are in [docs/decisions](docs/decisions/README.md).

## Language

### People and phones

**Patient**:
The person a report is about (in the story, a parent).
_Avoid_: parent (only in UI copy and the story), user

**Caregiver**:
A family member who sends reports in and checks values.
_Avoid_: reviewer, user, sibling

**Family phone**:
A phone number allowed to send documents on WhatsApp; its owner may be a patient or a caregiver.
_Avoid_: allowed sender, sender

**Stranger**:
A phone that sends a file on WhatsApp but is not a family phone. It gets no reply, and nothing of the message is kept.
_Avoid_: unknown sender

### What arrives and what it holds

**Approved source**:
A document the guard lets through to the model: a synthetic report with a valid test code, a public-dataset image whose privacy check is recorded, or one of the committed demo files. Real family reports are never one in this build.
_Avoid_: valid file, allowed file

**Source guard**:
The check every document passes before anything reads it. It decides whether the document is an approved source, and guards against accidents, not attackers.
_Avoid_: security check, filter

**Privacy check**:
A look, by a person or an AI (said every time), at a public-dataset image for personal details left after redaction. Only images that pass may become approved sources.
_Avoid_: PII check (in prose)

**Refused document**:
A document the source guard or the size limit turned away. Only its fingerprint and the reason are kept.
_Avoid_: rejected (that is a value), invalid file

**Synthetic report**:
A fictional lab report generated for testing, watermarked SYNTHETIC and carrying a test code on every page.
_Avoid_: fake report, sample report

**Test code**:
The signed code printed on each page of a synthetic report, which makes it an approved source.
_Avoid_: QR (in user-facing prose)

**Document**:
One received file, from an upload or one WhatsApp message; it may hold several reports.
_Avoid_: file (in prose), upload

**Channel**:
How a document arrived: a web upload, WhatsApp, or the demos, evaluation and seed tools.
_Avoid_: source (that is whether it is an approved source), sender

**Repeated file**:
The identical file received again; it is stored once and never read twice.
_Avoid_: duplicate, resent report (that is the same report in a different file)

**Report**:
One lab report, identified by its header; it may span pages of several documents. Two reports with the same header in one file are taken as one.
_Avoid_: document, PDF

**Resent report**:
The same report received again in a different file; it is linked to the first, and its values are already shown.
_Avoid_: duplicate, suppressed report

**Amendment**:
A report that changes some values of an earlier one; its changed values go to review and replace the old ones once verified.
_Avoid_: correction (that is a caregiver's edit), revision

**Header**:
What a page says about whose report it is and where it came from: the lab, the collection date and the patient's name. Pages are formed into reports by their headers.
_Avoid_: letterhead, metadata

**Continuation page**:
A page with no header of its own that belongs to the report before it, or, when it arrives as a file of its own, to a report a caregiver picks.
_Avoid_: page 2, orphan page

**Cumulative report**:
A report that prints earlier results in extra dated columns beside the current one. Only the current column holds values of this report; the others are repeated rows.
_Avoid_: trend report, history report

**Merge**:
A caregiver's "yes" to "same report?": the newer report's pages and values join the earlier report, and decided values are checked again.
_Avoid_: combine, dedupe

**Test**:
One thing a lab measures, whatever name a lab prints for it, e.g. Haemoglobin.
_Avoid_: analyte, parameter, investigation

**Collection date**:
The day the sample was taken, and the date a value belongs to; the report date (when the lab printed it) is used only to sanity-check dates.
_Avoid_: report date (for a value's date), test date

**Value**:
One test's number (or word result) on a report, with its unit, e.g. Haemoglobin 12.4 g/dL on the 12 Aug report.
_Avoid_: fact, result, reading

**Reference range**:
The lab's printed normal range for a test on a report.
_Avoid_: normal range, bio. ref. interval

**Abnormal**:
A value outside its printed reference range or flagged by the lab, by either read.
_Avoid_: out of range, high/low (as nouns)

**Plausible range**:
The values a test can physically take, whatever the lab. A value outside it is probably a misread, not a finding.
_Avoid_: normal range, reference range

**Lab flag**:
The lab's own mark next to a value (H, L, ↑, \*) saying it is abnormal.
_Avoid_: flag (alone), marker

### How a value is read

**Photo**:
A page whose words come from OCR of its image: a phone photo, a scan, or a PDF whose text lies over a page image. Never auto-checked.
_Avoid_: image page, scan (alone)

**Re-ask**:
The one time the model is asked about a page again, told which rows failed grounding.
_Avoid_: retry (that is a step's next attempt), second read

**Model read**:
The language model's reading of a page, citing the page's own words for every value.
_Avoid_: read A, extraction

**Table read**:
A rule-based reading of the same page's table, made without the model, used to cross-check the model read.
_Avoid_: read B, second reader, parser

**Grounded**:
A value whose test name, number and unit are words printed on the same row of the page; the review screen highlights those words.
_Avoid_: provenance, traced

**Layout**:
One lab's report format, recognised from its lab name, header words and column positions.
_Avoid_: template, format

**Trusted layout**:
A layout whose values may be auto-checked, earned by 3 clean reports and lost at the first correction, or rejection of a real row. Photos are never auto-checked, whatever the layout.
_Avoid_: known layout

**Clean report**:
A report whose every value, at least five of them, a caregiver verified with no correction and no rejection, all of it on text pages, its lab identified, and not a resent report or an amendment. Only clean reports earn a layout's trust; a rejected repeated row keeps a layout's trust but leaves the report not clean.
_Avoid_: verified report, good report

### How a value is trusted

**Gate**:
One automatic check a value must pass to be auto-checked. A gate that cannot apply counts as not passed.
_Avoid_: rule, validator

**Review reason**:
Anything that puts a value in front of a caregiver: a failed gate, or a condition that always needs a person (a photo, an abnormal value, a "less than" or word result, unsure OCR, a value moved to another report or patient).
_Avoid_: always-review, flag

**Auto-checked**:
A value that passed every gate with no review reason, so no caregiver looked at it; shown on the timeline, labelled, never in the doctor brief.
_Avoid_: auto-accepted, approved

**Verified**:
A value a caregiver confirmed against the highlighted spot on the page, including a corrected one.
_Avoid_: approved, reviewed, checked

**Already shown**:
A value not shown again because the same value is already shown: every value of a resent report, and the unchanged values of an amendment.
_Avoid_: suppressed, duplicate, resent (for a value)

**Correction**:
A caregiver's edit of a value's number or unit to what the page prints; the corrected value is verified.
_Avoid_: amendment (that is a later report), superseded

**Rejected**:
A value a caregiver ruled out as not a real result on the page; it is never shown.
_Avoid_: deleted, dismissed

### Where caregivers work and what they see

**Review queue**:
Everything waiting for a caregiver: values to check and questions.
_Avoid_: inbox (that lists documents), tasks

**Question**:
A decision about a report rather than a value that only a caregiver can make: whose report is this, or is this the same report as another.
_Avoid_: review item, prompt

**Unreadable page**:
A page the model could not read; a caregiver looks at it and closes it.
_Avoid_: page item

**Timeline**:
A patient's values over time; auto-checked values are labelled as such.
_Avoid_: history, chart

**Doctor brief**:
A patient's verified values only, the one thing meant to be shown to a doctor.
_Avoid_: brief (alone), summary, report

### How work runs and what is kept

**Step**:
One stage of reading a document (pages, words, extract, route), run by a worker and recorded attempt by attempt.
_Avoid_: job, task

**Attempt**:
One try at a step. A failed attempt is tried again later, up to a fixed number.
_Avoid_: retry (alone), run

**Quota wait**:
A step set aside until the model's free quota returns. It is not a failure and spends no attempt.
_Avoid_: deferral (in prose), throttle, stuck

**Could not be read**:
A document whose step gave up after its last attempt, or for a reason another attempt cannot fix. The reason is shown, and the document can be put back in the queue.
_Avoid_: dead, dead-lettered (in prose), failed

**Demo pack**:
The recorded model reads for the committed demo files, replayed so the demo needs no key and no quota.
_Avoid_: cache, fixtures

**Demo mode**:
Running with the demo pack in place of live model calls. A page not in the pack is never sent to the model.
_Avoid_: offline mode, mock mode

**Audit log**:
The record of every change, which can only be added to; each entry is chained to the one before.
_Avoid_: history, trace (that is the step record)

**Anchor**:
A copy of the audit log's latest link kept outside the database, which shows if recent entries were removed. On the same disk it makes tampering visible but does not prevent it.
_Avoid_: checkpoint, seal

**Document key**:
A random secret belonging to one document. The audit log uses it to fingerprint that document's values, so no value is ever written there.
_Avoid_: patient key, HMAC key (in prose)

**Erasure**:
Removing a document and everything read from it, then destroying its document key, so its fingerprints in the audit log no longer match anything.
_Avoid_: delete, purge

### How the system is judged

**Labelled truth**:
What a page really says, used to judge the system: written by the generator for synthetic reports, and by a blind labeller for real images (here an AI, said every time).
_Avoid_: ground truth (in prose), gold standard

**Shown value**:
A value on a patient's timeline, auto-checked or verified; errors are measured among these, because a family member or doctor could see them.
_Avoid_: output, result

**Simulated caregiver**:
A stand-in in the evaluation that answers the review queue from the labelled truth and never errs; it shows what reaches review, not how well people review.
_Avoid_: simulated reviewer, oracle

**Model read accuracy**:
How well the model read alone finds a page's rows and reads them right, before any gate or review; reported as F1, with precision (of what it read, how much was right) and recall (of what the page has, how much it found).
_Avoid_: extraction quality, accuracy (alone)

**Critical error**:
A shown value whose number, unit, test, patient or collection date is wrong, or that is not on the page at all.
_Avoid_: mistake, bug

**Range error**:
A shown value whose reference range or flag differs from the page; counted and reported, but lesser than a critical error.
_Avoid_: minor error

**Silent error**:
A critical error in an auto-checked value, one no person looked at; the headline safety number.
_Avoid_: undetected error, false accept

**Slice**:
One set of reports the evaluation runs on: known layouts (synthetic reports in the layouts the table read was built on), new layouts (synthetic layouts written after it was frozen), real images (public lab report images) and the grouping check.
_Avoid_: A, B, C, G (as names)

**Review rate**:
The share of read values the system put in front of a caregiver; the workload number.
_Avoid_: review load, manual rate

**Auto-check share**:
The share of read values the system auto-checked; the time saved. With the review rate it need not reach 100 %, because some values are rejected or already shown.
_Avoid_: automation rate, auto-accept share

**Repeated row**:
A second copy of a test's value on the same page, such as the same result in S.I. units or an older column of a cumulative report.
_Avoid_: duplicate (except in the reject reason "Duplicate row")

**Escaped fault**:
A planted error that was auto-checked with the wrong value, the thing the gates exist to prevent; a planted error is otherwise caught, had no effect, or was not tested (its layout was not trusted).
_Avoid_: missed fault, harmless (use "no effect")
