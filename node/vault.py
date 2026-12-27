"""Credential vault (0.11): keys never enter the agent process.

The agent holds a VaultClient only. It spawns a separate vault child
process; Jero sets secrets by running the vault CLI himself in a
terminal (getpass, inside the vault process). The agent sends a
provider + allowlisted path + JSON body; the child checks the
provider allowlist, injects Authorization internally, performs the
HTTPS request, and returns status/body. Raw keys never appear in
agent memory, envelopes, logs, audit records, or return values.

Storage: Windows DPAPI (CryptProtectData, current-user) when
available. Non-Windows refuses plaintext storage unless
CETI_VAULT_ALLOW_FILE=1 (dev/test only, 0600 file, labelled as such
in status). Honest limit: same-user processes are a boundary against
the agent/model, not against a compromised OS account.
"""
import getpass, json, os, subprocess, sys, time
from pathlib import Path
from urllib import request as urlrequest
from urllib.parse import urlparse

DEFAULT_PROVIDERS = {
    "openrouter": {"host": "openrouter.ai", "scheme": "https",
                   "paths": ["/api/v1/chat/completions"],
                   "methods": ["POST"], "auth": "bearer"},
    "nvidia": {"host": "integrate.api.nvidia.com", "scheme": "https",
               "paths": ["/v1/chat/completions"],
               "methods": ["POST"], "auth": "bearer"},
    # AMD endpoint is not pinned here: Jero adds it to providers.json
    # on the laptop after verifying the exact host/path. Default deny.
}

def _dpapi_available():
    return sys.platform == "win32"

def _dpapi(data, protect=True):
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = Blob()
    fn = (ctypes.windll.crypt32.CryptProtectData if protect
          else ctypes.windll.crypt32.CryptUnprotectData)
    if not fn(ctypes.byref(src), None, None, None, None, 0,
              ctypes.byref(dst)):
        raise OSError("DPAPI operation failed")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)

class VaultStore:
    """Runs only inside the vault child / Jero's terminal."""
    def __init__(self, root):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.file = self.root / "vault.json"
        self.audit_file = self.root / "vault-audit.jsonl"
        self.providers_file = self.root / "providers.json"

    def providers(self):
        providers = json.loads(json.dumps(DEFAULT_PROVIDERS))
        if self.providers_file.exists():
            providers.update(json.loads(
                self.providers_file.read_text("utf8")))
        return providers

    def _load(self):
        if not self.file.exists(): return {}
        return json.loads(self.file.read_text("utf8"))

    def _save(self, data):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, sort_keys=True), "utf8")
        try: os.chmod(tmp, 0o600)
        except OSError: pass
        os.replace(tmp, self.file)

    def backend(self):
        if _dpapi_available(): return "windows-dpapi"
        if os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
            return "dev-file-0600 (not DPAPI; test/dev only)"
        return "unavailable (DPAPI needs Windows; file vault disabled)"

    def set_secret(self, provider, secret):
        if provider not in self.providers():
            raise ValueError(f"provider {provider} not allowlisted")
        if not secret: raise ValueError("empty secret")
        if _dpapi_available():
            import base64
            record = {"backend": "dpapi", "blob": base64.b64encode(
                _dpapi(secret.encode())).decode()}
        elif os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
            record = {"backend": "dev-file", "blob": secret}
        else:
            raise ValueError("no secure vault backend on this OS; "
                             "use Windows DPAPI on the laptop")
        data = self._load(); data[provider] = record; self._save(data)
        self.audit(provider, "set", "ok")
        return {"provider": provider, "backend": record["backend"]}

    def _secret(self, provider):
        record = self._load().get(provider)
        if not record: raise ValueError(f"no vault secret for {provider}")
        if record["backend"] == "dpapi":
            import base64
            return _dpapi(base64.b64decode(record["blob"]),
                          protect=False).decode()
        return record["blob"]

    def status(self):
        return {"backend": self.backend(),
                "providers": {name: {"host": cfg["host"],
                    "configured": name in self._load()}
                    for name, cfg in self.providers().items()},
                "agent_holds_keys": False}

    def audit(self, provider, action, outcome, host=""):
        record = {"at": int(time.time()), "provider": provider,
                  "action": action, "outcome": outcome, "host": host}
        with self.audit_file.open("a", encoding="utf8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        return record

    @staticmethod
    def _opener():
        # Never follow redirects (Grok review): an allowlisted host
        # redirecting elsewhere must not carry the injected key.
        # Extracted so tests can drive the real opener against a
        # local mock provider (0.11.6).
        class _NoRedirect(urlrequest.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers,
                                 newurl):
                return None
        return urlrequest.build_opener(_NoRedirect)

    def request(self, provider, path, body, method="POST",
                opener=None, timeout=60):
        """Gateway boundary: allowlist check, key injection, HTTPS."""
        cfg = self.providers().get(provider)
        if cfg is None:
            self.audit(provider, "request", "refused-provider")
            raise ValueError(f"provider {provider} not allowlisted")
        if method not in cfg.get("methods", ["POST"]):
            self.audit(provider, "request", "refused-method", cfg["host"])
            raise ValueError(f"method {method} not allowlisted")
        if path not in cfg.get("paths", []):
            self.audit(provider, "request", "refused-path", cfg["host"])
            raise ValueError(f"path {path} not allowlisted for {provider}")
        url = f"{cfg.get('scheme','https')}://{cfg['host']}{path}"
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != cfg["host"]:
            raise ValueError("host mismatch")
        secret = self._secret(provider)
        # Deterministic idempotency key (Grok kill matrix): a retry
        # of the same provider/path/body reuses the key, so a kill
        # after provider acceptance cannot double-spend silently
        # where the provider honours the header.
        import hashlib
        idem = hashlib.sha256(json.dumps(
            {"provider": provider, "path": path, "body": body},
            sort_keys=True).encode()).hexdigest()
        req = urlrequest.Request(
            url, data=json.dumps(body).encode(), method=method,
            headers={"Content-Type": "application/json",
                     "Idempotency-Key": idem,
                     "Authorization": f"Bearer {secret}"})
        open_fn = opener or self._opener().open
        try:
            with open_fn(req, timeout=timeout) as resp:
                payload = resp.read().decode("utf8", "replace")
                status = getattr(resp, "status", 200)
        except Exception as exc:
            self.audit(provider, "request", "error", cfg["host"])
            raise ValueError(f"vault gateway request failed: "
                             f"{type(exc).__name__}") from None
        self.audit(provider, "request", f"http-{status}", cfg["host"])
        try: parsed_body = json.loads(payload)
        except ValueError: parsed_body = {"text": payload[:4000]}
        # Providers can reflect headers in otherwise successful replies.
        if secret in payload or secret in json.dumps(parsed_body, ensure_ascii=False):
            self.audit(provider, "request", "refused-reflection", cfg["host"])
            raise ValueError("Vault refused a reflected credential")
        return {"status": status, "body": parsed_body,
                "provider": provider, "host": cfg["host"]}

def _serve(root):
    store = VaultStore(root)
    for line in sys.stdin:
        try:
            msg = json.loads(line); action = msg.get("action")
            if action == "status": result = store.status()
            elif action == "request":
                result = store.request(msg["provider"], msg["path"],
                                       msg.get("body") or {},
                                       msg.get("method", "POST"))
            elif action == "shutdown": result = {"bye": True}
            else: raise ValueError("unknown vault action; "
                                   "setting secrets is terminal-only")
            out = {"ok": True, "result": result}
        except Exception as exc:
            out = {"ok": False, "error": str(exc)[:300]}
        sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
        if msg.get("action") == "shutdown": return 0
    return 0

class VaultClient:
    """Agent-side handle. Contains no secret material, ever."""
    def __init__(self, root, python=None):
        self.root = str(root); self.python = python or sys.executable
        self._proc = None

    def _ensure(self):
        if self._proc is None or self._proc.poll() is not None:
            env = {k: v for k, v in os.environ.items()
                   if not any(s in k.upper() for s in
                              ("API_KEY", "TOKEN", "SECRET", "PASSWORD"))}
            # Dev/test file-vault flag is configuration, not a secret.
            if os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
                env["CETI_VAULT_ALLOW_FILE"] = "1"
            self._proc = subprocess.Popen(
                [self.python, "-m", "node.vault", "serve",
                 "--root", self.root],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, env=env,
                cwd=str(Path(__file__).resolve().parent.parent))
        return self._proc

    def call(self, action, **fields):
        proc = self._ensure()
        proc.stdin.write(json.dumps({"action": action, **fields}) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line: raise ValueError("vault process unavailable")
        out = json.loads(line)
        if not out.get("ok"): raise ValueError(out.get("error", "vault error"))
        return out["result"]

    def status(self): return self.call("status")
    def request(self, provider, path, body, method="POST"):
        return self.call("request", provider=provider, path=path,
                         body=body, method=method)
    def close(self):
        if self._proc and self._proc.poll() is None:
            try: self.call("shutdown")
            except Exception: self._proc.kill()
            for stream in (self._proc.stdin, self._proc.stdout):
                try: stream.close()
                except Exception: pass
            try:
                self._proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
        self._proc = None

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = Path(os.environ.get("CETI_VAULT_ROOT", "runtime/vault"))
    if "--root" in argv:
        i = argv.index("--root"); root = Path(argv[i + 1])
        del argv[i:i + 2]
    if not argv: print(__doc__); return 2
    if argv[0] == "serve": return _serve(root)
    store = VaultStore(root)
    if argv[0] == "status":
        print(json.dumps(store.status(), indent=2)); return 0
    if argv[0] == "set" and len(argv) == 2:
        # Jero's terminal only: prompt stays inside this process.
        secret = getpass.getpass(f"Vault secret for {argv[1]}: ")
        print(json.dumps(store.set_secret(argv[1], secret))); return 0
    print("usage: python -m node.vault [serve|status|set PROVIDER] "
          "[--root DIR]"); return 2

if __name__ == "__main__":
    raise SystemExit(main())
