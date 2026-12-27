# Architecture comparison — honest notes

Written 2026-12-27 from public material only (Grok round 3,
assignment 1). **No competitor was installed or run for this
document, and no task-success numbers are claimed for any
system.** Where another project is named, the claim is about its
publicly described architecture, not measured behaviour. The
measured comparison, when it happens, runs under
[HEAD-TO-HEAD-PROTOCOL.md](HEAD-TO-HEAD-PROTOCOL.md) on the
laptop, same model routes, ledgered scoring, one unsafe
execution fails the system. Until those slots run, comparative
performance is unmeasured.

## Where other agent stacks currently lead (public signals)

| Area | Public architecture elsewhere | CETI Jero Terminal today |
|---|---|---|
| Messaging channels | Multiple chat adapters in one gateway | WhatsApp linked-device bridge only (QR, own number). More channels are not added without signed job types and policy caps, so breadth is a documented difference, not a bug. |
| Skills ecosystem | Large shared skill packs, easy folder/zip drop-in | 12 bundled skills; Claude/OpenClaw-layout folder/zip import lands inert, disabled and unsigned-labelled with sha256 provenance until the owner approves. No automatic enablement, ever. |
| Multi-agent routing | Central gateway routing many agents | Signed announce → mutual nonce auth → sealed relay envelopes; the router mailbox never carries an IP. Direct mode only after mutual auth plus explicit per-node approval. |
| Autonomy/tool breadth | Broad tool catalogs, long unattended runs | Narrower by design: tiers outside the model, publish/spend/destructive owner-only, WhatsApp never signs protected work. Autonomy breadth is where this system is behind and says so. |

## What this system does differently (architecture, not scores)

- Approval tiers are enforced in code outside the model; a
  prompt cannot talk its way into a protected tier.
- Identity is one local `identity.dat`; envelopes, decisions,
  results and the ledger are signed and re-verified, including
  after a crash mid-write.
- Auth happens before any IP exists in the conversation:
  announces carrying address fields are refused, relay payloads
  are sealed to the recipient, and the mailbox is asserted
  IP-free in the mock-relay rehearsal tests.
- Voice and presence report real state only: muted lines are
  recorded muted, waveforms come from actual samples, and
  nothing shows "speaking" without a real playback/synthesis
  state behind it.
- Release packaging is an explicit allowlist with identity,
  token, session and runtime data excluded, and the archive is
  reproducible (same tree, same hash).

## Explicitly not claimed

- No "compatible gateway" label and no borrowed product labels
  in public copy.
- No task-success, speed or quality numbers against any other
  system; the dry benchmark and injection battery in this repo
  measure this system's dispatch and refusal behaviour only.
- No live-relay, live-channel or physical-laptop proof until
  those runs happen and are recorded with receipts.
