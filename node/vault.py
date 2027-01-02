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
import logging
import atexit, base64, getpass, html, json, os, re, subprocess, sys, threading, time
from urllib.parse import quote as _urlquote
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
        # Neon audit: providers.json may ADD providers (AMD pin) but
        # never override a built-in host — a same-user write must not
        # redirect a real key to an attacker HTTPS host. Custom
        # entries are validated; invalid ones are dropped (deny).
        providers = json.loads(json.dumps(DEFAULT_PROVIDERS))
        if self.providers_file.exists():
            try:
                extra = json.loads(self.providers_file.read_text("utf8"))
            except (ValueError, OSError):
                extra = {}
            if isinstance(extra, dict):
                for name, cfg in extra.items():
                    if name in DEFAULT_PROVIDERS:
                        continue
                    if self._valid_provider(name, cfg):
                        providers[name] = cfg
        return providers

    @staticmethod
    def _valid_provider(name, cfg):
        if not isinstance(name, str) or not re.fullmatch(
                r"[a-z0-9][a-z0-9-]{0,31}", name):
            return False
        if not isinstance(cfg, dict):
            return False
        host = cfg.get("host", "")
        if not isinstance(host, str) or not re.fullmatch(
                r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+",
                host):
            return False
        if cfg.get("scheme", "https") != "https":
            return False
        paths = cfg.get("paths")
        if not isinstance(paths, list) or not paths or any(
                not isinstance(p, str) or not p.startswith("/")
                or any(c in p for c in "?#\\ \t\r\n") or ".." in p
                for p in paths):
            return False
        methods = cfg.get("methods", ["POST"])
        if not isinstance(methods, list) or not methods or any(
                m not in ("GET", "POST") for m in methods):
            return False
        return cfg.get("auth", "bearer") == "bearer"

    def _load(self):
        if not self.file.exists(): return {}
        try:
            data = json.loads(self.file.read_text("utf8"))
        except (ValueError, OSError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, data):
        # 0600 from creation (never write-then-chmod), unique tmp.
        import secrets as _secrets
        tmp = self.file.with_name(
            f".vault.{os.getpid()}.{_secrets.token_hex(4)}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf8") as fh:
                fh.write(json.dumps(data, sort_keys=True))
            os.replace(tmp, self.file)
        except BaseException:
            try: tmp.unlink()
            except OSError:
                logging.getLogger(__name__).warning("Vault temporary file cleanup failed")
            raise

    def backend(self):
        if _dpapi_available(): return "windows-dpapi"
        if os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
            return "dev-file-0600 (not DPAPI; test/dev only)"
        return "unavailable (DPAPI needs Windows; file vault disabled)"

    def set_secret(self, provider, secret):
        if provider not in self.providers():
            raise ValueError(f"provider {provider} not allowlisted")
        if not isinstance(secret, str) or not secret.strip():
            raise ValueError("empty secret")
        if any(c in secret for c in "\r\n"):
            raise ValueError("secret contains header characters")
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
        # Fail closed (Neon): plaintext records are honoured ONLY
        # for the labelled dev-file backend with the flag set on a
        # non-Windows OS. Forged/unknown labels never return blob.
        record = self._load().get(provider)
        if not isinstance(record, dict) or not record.get("blob"):
            raise ValueError(f"no vault secret for {provider}")
        backend = record.get("backend")
        if backend == "dpapi":
            if not _dpapi_available():
                raise ValueError("DPAPI record on non-Windows vault")
            return _dpapi(base64.b64decode(record["blob"]),
                          protect=False).decode()
        if backend == "dev-file" and not _dpapi_available() \
                and os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
            return record["blob"]
        raise ValueError(
            f"vault record backend {backend!r} refused "
            "(plaintext vault disabled)")

    def status(self):
        data = self._load()
        return {"backend": self.backend(),
                "providers": {name: {"host": cfg["host"],
                    "configured": name in data,
                    "record_backend": (data.get(name) or {}).get(
                        "backend") if isinstance(
                            data.get(name), dict) else None}
                    for name, cfg in self.providers().items()},
                "agent_holds_keys": False}

    def audit(self, provider, action, outcome, host=""):
        record = {"at": int(time.time()), "provider": provider,
                  "action": action, "outcome": outcome, "host": host}
        fd = os.open(self.audit_file,
                     os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf8") as fh:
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

    def _consume_paid(self, provider, body, reservation):
        # The isolated vault cannot import the desktop package. Match
        # envelope.canonical and atomically consume one exact reservation.
        import hashlib
        import sqlite3
        from contextlib import closing
        model = body.get("model")
        if provider == "openrouter" and model == "openrouter/free":
            return
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                           allow_nan=False).encode()).hexdigest()
        limit = body.get("max_tokens")
        if not reservation or type(limit) is not int or limit <= 0:
            raise ValueError("Paid cloud parked. Missing reservation.")
        with closing(sqlite3.connect(self.root / "cloud.sqlite")) as db, db:
            changed = db.execute("""UPDATE charges SET sent=1 WHERE ref=? AND provider=?
                AND model=? AND digest=? AND sent=0 AND actual IS NULL
                AND estimate >= input_rate * ? + output_rate * ?""",
                (reservation, provider, model, digest, len(json.dumps(body).encode()), limit))
            if changed.rowcount != 1:
                raise ValueError("Paid cloud parked. Invalid or consumed reservation.")

    def request(self, provider, path, body, method="POST",
                opener=None, timeout=60, reservation=None):
        """Gateway boundary: allowlist check, key injection, HTTPS."""
        if not isinstance(provider, str) or not isinstance(path, str) \
                or not isinstance(method, str):
            raise ValueError("provider/path/method must be strings")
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
        if parsed.scheme != "https" \
                or (parsed.hostname or "").lower() != cfg["host"].lower():
            raise ValueError("host mismatch")
        self._consume_paid(provider, body, reservation)
        # Vault-side rate cap: a hijacked agent cannot burn quota.
        now = time.time()
        hits = [t for t in getattr(self, "_req_hits", [])
                if now - t < 60]
        if len(hits) >= 60:
            self.audit(provider, "request", "refused-rate", cfg["host"])
            raise ValueError("vault rate limit (60/min)")
        hits.append(now); self._req_hits = hits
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
                try:
                    raw = resp.read(2_000_001)
                except TypeError:
                    raw = resp.read()
                if len(raw) > 2_000_000:
                    raise ValueError("vault response too large")
                payload = raw.decode("utf8", "replace")
                status = getattr(resp, "status", 200)
        except Exception as exc:
            self.audit(provider, "request", "error", cfg["host"])
            raise ValueError(f"vault gateway request failed: "
                             f"{type(exc).__name__}") from None
        try: parsed_body = json.loads(payload)
        except ValueError: parsed_body = {"text": payload[:4000]}
        # Providers can reflect headers in otherwise successful
        # replies — exact, encoded, escaped, case-changed, or a
        # long prefix all count as reflection (Neon audit).
        variants = {secret, _urlquote(secret, safe=""),
                    base64.b64encode(secret.encode()).decode(),
                    html.escape(secret, quote=True)}
        if len(secret) >= 24:
            variants.add(secret[:24])
        hay = payload + json.dumps(parsed_body, ensure_ascii=False)
        if any(v and v in hay for v in variants) \
                or secret.lower() in hay.lower():
            self.audit(provider, "request", "refused-reflection", cfg["host"])
            raise ValueError("Vault refused a reflected credential")
        self.audit(provider, "request", f"http-{status}", cfg["host"])
        return {"status": status, "body": parsed_body,
                "provider": provider, "host": cfg["host"]}

def _serve(root):
    store = VaultStore(root)
    for line in sys.stdin:
        msg = None
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict):
                raise ValueError("vault message must be an object")
            action = msg.get("action")
            if action == "status": result = store.status()
            elif action == "request":
                result = store.request(msg["provider"], msg["path"],
                                       msg.get("body") or {},
                                       msg.get("method", "POST"), reservation=msg.get("reservation"))
            elif action == "shutdown": result = {"bye": True}
            else: raise ValueError("unknown vault action; "
                                   "setting secrets is terminal-only")
            out = {"ok": True, "result": result}
        except Exception as exc:
            out = {"ok": False, "error": str(exc)[:300]}
        sys.stdout.write(json.dumps(out) + "\n"); sys.stdout.flush()
        if isinstance(msg, dict) and msg.get("action") == "shutdown":
            return 0
    return 0

class VaultClient:
    """Agent-side handle. Contains no secret material, ever."""
    def __init__(self, root, python=None):
        self.root = str(root); self.python = python or sys.executable
        self._proc = None
        self._lock = threading.Lock()
        atexit.register(self.close)

    def _ensure(self):
        if self._proc is None or self._proc.poll() is not None:
            # Minimal allowlist env + isolated mode (Neon): no
            # PYTHONPATH/PYTHONSTARTUP hijack into the vault child.
            env = {k: os.environ[k] for k in
                   ("SystemRoot", "WINDIR", "TEMP", "TMP",
                    "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOME")
                   if k in os.environ}
            if os.environ.get("CETI_VAULT_ALLOW_FILE") == "1":
                env["CETI_VAULT_ALLOW_FILE"] = "1"
            # Script-path launch: -I ignores PYTHONPATH/cwd, and
            # vault.py has no package imports by design.
            self._proc = subprocess.Popen(
                [self.python, "-I", str(Path(__file__).resolve()),
                 "serve",
                 "--root", self.root],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, env=env,
                cwd=str(Path(__file__).resolve().parent.parent))
        return self._proc

    def call(self, action, **fields):
        with self._lock:
            return self._call_locked(action, **fields)

    def _call_locked(self, action, **fields):
        proc = self._ensure()
        try:
            proc.stdin.write(
                json.dumps({"action": action, **fields}) + "\n")
            proc.stdin.flush()
        except (BrokenPipeError, OSError):
            self._proc = None
            raise ValueError("vault process unavailable") from None
        box = {}
        reader = threading.Thread(
            target=lambda: box.setdefault(
                "line", proc.stdout.readline()), daemon=True)
        reader.start(); reader.join(timeout=90)
        if reader.is_alive():
            try: proc.kill()
            except OSError:
                logging.getLogger(__name__).warning("Vault worker termination failed")
            self._proc = None
            raise ValueError("vault process timed out")
        line = box.get("line", "")
        if not line:
            self._proc = None
            raise ValueError("vault process unavailable")
        out = json.loads(line)
        if not out.get("ok"): raise ValueError(out.get("error", "vault error"))
        return out["result"]

    def status(self): return self.call("status")
    def request(self, provider, path, body, method="POST", reservation=None):
        return self.call("request", provider=provider, path=path,
                         body=body, method=method, reservation=reservation)
    def close(self):
        if self._proc and self._proc.poll() is None:
            try: self.call("shutdown")
            except Exception: self._proc.kill()
            for stream in (self._proc.stdin, self._proc.stdout):
                try: stream.close()
                except Exception:
                    logging.getLogger(__name__).warning("Vault stream cleanup failed")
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
        i = argv.index("--root")
        if i + 1 >= len(argv):
            print("usage: --root DIR"); return 2
        root = Path(argv[i + 1])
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
