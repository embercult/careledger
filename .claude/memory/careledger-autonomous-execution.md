---
name: careledger-autonomous-execution
description: CareLedger build — merge reviewed steps into main and start the next step without asking
metadata:
  node_type: memory
  type: feedback
  originSessionId: 59a7c73a-9776-4106-8b5b-959b3c664539
  modified: 2026-12-17T10:14:29.029Z
---

For the CareLedger build, the user wants fully autonomous progress: after a step passes its tests and the
independent review fixes, fast-forward merge it into local `main` and go straight on to planning and
building the next step. Do not stop to ask about merges, plans or next steps.

**Why:** said 2026-12-17 ("keep merging and doing next steps dont wait on me at all"), after earlier asking
"what are we waiting for?" when I paused between plan and execution.

**How to apply:** only stop for things that are truly theirs (secrets, accounts, pushing to a remote/GitHub,
personal content like the video hook). Local merges are fine. Still report progress, rulings and deferred
minors at milestones. See [[careledger-track-decisions]].
