# Isolation review

Compared source on desktop 49a3cbf and NanoClaw 61638d9. No rival install.

| Control | NanoClaw source | Desktop evidence and decision |
|---|---|---|
| Session and group boundaries | [Session mounts](https://github.com/nanocoai/nanoclaw/blob/61638d9713c4f532ed0cf6b34236d7b05e8643be/src/container-runner.ts#L1184) | node/isolation.py mounts an approved checkout writable. Group tenancy, disposable directory copies and recursive secret removal remain gaps. Use a clean dedicated checkout. |
| Credential injection | [Gateway design](https://github.com/nanocoai/nanoclaw/blob/61638d9713c4f532ed0cf6b34236d7b05e8643be/docs/SECURITY.md) | app.complete accepted API keys through Connections despite node/vault.py. Route direct cloud chat through signed dispatch and the child gateway. The host records a request digest and route. Non-free or large requests require the local desktop confirmation. Enter credentials in the vault terminal. |
| Network controls | [Optional internal network](https://github.com/nanocoai/nanoclaw/blob/61638d9713c4f532ed0cf6b34236d7b05e8643be/src/egress-lockdown.ts#L2) | node/worker.py supplied NAT by default. Worker flags now disable the NIC. node/isolation.run_check refuses online checks without explicit owner permission and refuses offline host fallback. QEMU dev mode only produces a plan. |

These two changes cover direct desktop cloud chat and default network access.
The owner flag at the Python development API depends on its trusted caller.
A full privileged host compromise, process memory inspection, arbitrary secret
encoding, live provider responses, actual packet flow, DPAPI and native dialog
behaviour remain outside the fixture evidence. AMD requires a trusted HTTPS
host and /v1/chat/completions in the vault provider configuration.
