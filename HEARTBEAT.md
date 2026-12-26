# HEARTBEAT.md — checklist run every beat (default 30 min)

Quiet when healthy. Surface only material changes.

- [ ] Pending approvals: any envelope waiting on Mya or Jero?
- [ ] Job health: queued/running jobs stuck past their estimate?
- [ ] Schedules due: tick the scheduler; missed runs collapse to one.
- [ ] Ledger: verify the hash chain.
- [ ] Disk: free space above 10 GB (renders + model bundles are big)?
- [ ] GPU: free VRAM sane before proposing a render batch?
- [ ] Links: WhatsApp / Drive paired, or honestly not paired?

Beat state lands in `node-state/heartbeat.json` and shows on the
machine's virtual terminal as alive/stale.
