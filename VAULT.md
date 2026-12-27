# Credential vault — keys never enter the agent process

Cloud API keys live in a separate vault process. The agent sends
provider + allowlisted path + JSON body; the vault checks the
provider allowlist (host/path/method), injects `Authorization`
internally, performs the HTTPS request, and returns status/body.
Raw keys never appear in agent memory, envelopes, logs, audit
records, or return values.

## Set a secret (Jero's terminal only)

```powershell
python -m node.vault set openrouter --root runtime\vault
python -m node.vault status --root runtime\vault
```

The prompt runs inside the vault process (`getpass`). There is no
agent/UI action that sets or reads a secret.

## Storage

- Windows: DPAPI (`CryptProtectData`, current user) blob.
- Non-Windows: refuses plaintext storage. Dev/test only:
  `CETI_VAULT_ALLOW_FILE=1` stores a 0600 file, labelled in status.
- AMD: endpoint not pinned by default. Add the verified host/path
  to `runtime/vault/providers.json` on the laptop; default is deny.

## Honest limits

Same-user process separation protects keys from the agent/model and
from envelopes/logs; it is not a boundary against a compromised OS
account. Live DPAPI + provider call proof is owed on the laptop.
