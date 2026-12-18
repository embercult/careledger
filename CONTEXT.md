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

### What arrives and what it holds

**Approved source**:
A document the guard lets through to the model: a synthetic report with a valid test code, a public-dataset image whose privacy check is recorded, or one of the committed demo files. Real family reports are never one in this build.
_Avoid_: valid file, allowed file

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
One lab report, identified by its header (lab, collection date, patient); it may span pages of several documents.
_Avoid_: document, PDF

**Resent report**:
The same report received again in a different file; it is linked to the first, and its values are already shown.
_Avoid_: duplicate, suppressed report

**Amendment**:
A report that changes some values of an earlier one; its changed values go to review and replace the old ones once verified.
_Avoid_: correction (that is a caregiver's edit), revision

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

### How a value is read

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
A layout whose values may be auto-checked, earned by 3 reports verified with no correction and lost at the first correction or rejection. Photos are never auto-checked, whatever the layout.
_Avoid_: known layout

### How a value is trusted

**Gate**:
One automatic check a value must pass to be auto-checked.
_Avoid_: rule, validator

**Review reason**:
Anything that puts a value in front of a caregiver: a failed gate, or a condition that always needs a person (a photo, an abnormal value, a "less than" or word result, unsure OCR).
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
