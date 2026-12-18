# Grill: evaluation and safety claims (with the owner; all answered "as recommended")

1. Labelled truth: what a page really says. From the generator for synthetic reports, from a blind AI labeller (said every time) for real images. Avoid "ground truth" in prose.
2. Shown value: auto-checked or verified.
3. Critical error: a shown value whose number, unit, test, patient or collection date is wrong, or which is not on the page.
4. Range error: counted separately. Ranges compared after normalising spaces, dashes and "to", numbers as numbers; flags as high / low / none. A missing flag where the page prints one is an error; out-of-range with no printed flag is not.
5. Silent error: a critical error in an auto-checked value. The headline, with its bound counted over reports and said in plain words.
6. Slices: Known layouts, New layouts, Real images, Grouping check.
7. Fault outcomes: caught, escaped, no effect (was "harmless"), not tested; fault kinds get plain names. Escaped fault is a glossary term.
8. "Duplicates rejected" becomes "Repeated rows rejected"; Repeated row is a glossary term.
9. Simulated caregiver: answers the review queue from the labelled truth and never errs; every claim about verified values carries that caveat.
10. Model read accuracy: F1, with precision and recall in plain words.
11. Review rate and auto-check share: measured over the values the model read, before any caregiver acted.
12. Variance: a fixed 10-page subset rerun twice with the cache off, publishing how many values changed.
13. The gemini-3.8-flash sample leaves the default run (kept behind --flash-sample).
14. Real-image labels gain the printed collection date from a blind AI labeller ("none printed" allowed).
15. The evaluation run in progress was stopped so that one run uses the final rules.
