# CETI router transport (0.9.9)

Same CETI router / ceti-node system for every peer — Android lite
phone, Desktop full laptop workbench, other CETI nodes. One
`identity.dat` substrate, one signed-envelope format
(`node/envelope.py`), tiers enforced outside the model on the
executing node. Protected work (publish/spend/destructive) stays
owner-only local approval; the router can never approve anything.

## Authentication before IP disclosure

```
Phone (Android lite)          CETI router            Laptop (Desktop full)
        |                          |                          |
        |-- signed announce ------>|<----- signed announce ---|
        |   node id + pubkey +     |   directory: announces   |
        |   capabilities, NO IP    |   only, no IPs stored    |
        |                          |                          |
        |-- challenge (nonce) ---->|-- relay ---------------->|
        |<-- signed response ------|<-- relay ----------------|
        |-- signed response ------>|-- relay ---------------->|
        |   (mutual: both prove    |                          |
        |    identity vs allowlist)|                          |
        |                          |                          |
        |-- sealed envelope ------>|-- relay ---------------->|
        |   (ECDH+AES-GCM to       |   router sees ids/size/  |
        |    laptop pubkey)        |   timing, not payload    |
        |<-- sealed signed result -|<-- relay ----------------|
        |                          |                          |
        |   OPTIONAL direct, only after mutual auth AND       |
        |   per-node direct approval on both sides:           |
        |-- sealed+signed {ip,port} -> relay -> laptop        |
```

Rules, enforced in `node/router.py` and tested in
`tests/test_099.py`:

1. **Announce carries no IP.** Node id, public key, fingerprint,
   branch, capabilities. An announce with address fields is
   refused by verification and by the router contract.
2. **Mutual nonce challenge.** Each side signs the other's
   nonce, bound to both node ids, verified against the
   allowlisted identity public key. Unknown nodes fail closed
   (default state `deny`).
3. **Relay-only by default.** Envelopes flow through router
   mailboxes; peers never learn each other's IP. The laptop
   polls — no inbound ports at home.
4. **Direct is optional and gated.** Only after mutual auth AND
   explicit per-node `direct_allowed` approval; the IP travels
   inside a signed + recipient-encrypted handshake payload.
   Never broadcast, never to unauthenticated nodes.
5. **Failed auth is silent.** Drop, rate-limit (5 failures /
   5 min), ledger audit. Deny and mute peers' jobs drop the
   same way; mute still records announces.
6. **Per-node service permissions.** `tts` / `image` / `chat` /
   `jobs` granted per peer; a node may only use services Jero
   granted it (Gopher-model discovery: announce lists,
   allow/deny/mute per node).
7. **Replay/tamper refused.** Envelope hashes seen once;
   signature/hash verification on every envelope.

## Payload privacy vs the router

Envelope JSON is sealed to the recipient public key: ephemeral
secp256k1 ECDH → HKDF-SHA256 → AES-256-GCM (`cryptography`,
pinned). The router sees sender/recipient node ids, size and
timing only. If `cryptography` is unavailable, sealing refuses
loudly — never plaintext under an encrypted label.

## Endpoint config

- `CETI_ROUTER_URL` — router base URL, Jero-configurable on the
  laptop. Default `https://relay.darknet.ca`. HTTPS required
  (local http only for development).
- `CETI_ROUTER_TOKEN` — optional bearer token, environment only,
  never in the repo, never in envelopes.
- `CETI_ROUTER_MODE` — `relay` (default) or `direct` (still
  gated per node as above).

Router API contract (`HttpRouterTransport`): POST
`/router/announce`, `/router/peers`, `/router/send`,
`/router/poll` with JSON bodies as in `node/router.py`.
`InMemoryRouter` implements the same contract for tests and
local two-node work.

**Live-relay proof is owed:** announce + mutual auth + a relay
job against the real relay from the laptop and phone. Until
then this is tested-contract, not live-proven.

## Offline behaviour

Sends while the router is unreachable persist to an outbox
(JSONL) and flush with exponential backoff (30s doubling, 1h
cap). Android lite composes offline the same way; signing and
tier checks happen on sync/execution, never skipped.

## Creation-ready quick-create

Workbench CREATE panel (Desktop) and the Android lite composer
subset compose signed jobs in one tap (`node/create.py`):
render batch (jtpixel + MOSS-uncensored stack defaults), story
chapter (R-rated forced local-only, adults-only), music track
(CETI sound engine), dev task (`mya/*` branch), research,
image edit (Desktop only). Results return as signed result
envelopes; gallery sidecars carry the envelope hash.

Artwork produced with a custom model via MGPU
