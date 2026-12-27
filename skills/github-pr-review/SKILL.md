---
name: github-pr-review
description: Review a GitHub pull request and report merge readiness
version: 1
triggers: [review pr, pull request, merge readiness]
permissions: [read, network, queue]
---

Diff against current main, run tests on a merged preview,
security scan, conflicts and exact changes listed. Merge is
Jero's tap; credit the author in the changelog.
