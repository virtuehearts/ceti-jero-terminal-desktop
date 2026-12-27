---
name: queue-triage
description: Triage the signed job queue: pending, blocked, review-parked
version: 1
triggers: [queue triage, what is pending, stuck jobs]
permissions: [read, queue]
---

List pending/queued/running/review with ages and blockers.
Crash-parked jobs need manual reconciliation, never auto-
retry. Recommend, Jero decides.
