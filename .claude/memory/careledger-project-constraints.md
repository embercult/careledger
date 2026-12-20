---
name: careledger-project-constraints
description: "CareLedger constraints decided by the user — Gemini free tier only, Indian data (synthetic or publicly published datasets), no deadline, Damco Engineer track"
metadata:
  node_type: memory
  type: project
  originSessionId: 59a7c73a-9776-4106-8b5b-959b3c664539
  modified: 2026-12-16T19:27:22.899Z
---

CareLedger = bounded-AI system for parents' scattered medical reports; submission for the Build at Damco challenge (Engineer track: public repo + video). No submission deadline (as of 2026-12-17).

User decisions: AI = Gemini API free tier only (no Claude/paid, no local models). Data = Indian only: synthetic reports OR publicly available online Indian datasets are fine (user clarified 2026-12-17 there is no hard synthetic-only rule). Private/family health data is not used. Stack: Python (FastAPI, Postgres job runner, OCR) + TypeScript UI. User machine: RTX 4080 SUPER 16 GB, 32 GB RAM, Windows 11.

**Why:** zero cost; free-tier data terms make private health data unsuitable for Gemini.

**How to apply:** respect each public dataset's licence/gating terms; synthetic reports use fictional labs. Related: [[careledger-track-decisions]].
