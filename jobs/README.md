# Job transport

Signed JSON only. The laptop polls by pulling this repo; no inbound
ports.

- `proposals/` — job envelopes signed by the proposing machine.
- `decisions/` — approve/reject decisions signed by Mya or Jero,
  bound to the envelope hash.
- `results/` — signed execution results from the laptop.

No secrets belong here: no API keys, no identity material. Cloud jobs
name provider + model only.
