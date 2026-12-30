"""One explicit loopback chat endpoint. No discovery, redirects, proxies or retries."""
from contextlib import contextmanager
import http.client
import json
import os
import re
import socket
import threading
import time
from pathlib import Path

from .autonomy_planner import SECRET_VALUE_RE, _extract_strict_json_object

ROUTES = {"ollama": (11434, "/api/chat"), "llama.cpp": (8080, "/v1/chat/completions")}
MAX_BYTES = 65536


def load_caller(root, *, chat=False):
    path = Path(root) / "node-state" / ("local-chat.json" if chat else "local-planner.json")
    try:
        config = json.loads(path.read_text("utf8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return InvalidConfig()
    if not isinstance(config, dict) or type(config.get("enabled")) is not bool:
        return InvalidConfig()
    if not config["enabled"]:
        return None
    try:
        return LocalCaller(path.parent, **{k: v for k, v in config.items() if k != "enabled"})
    except (TypeError, ValueError):
        return InvalidConfig()


class InvalidConfig:
    provider = model = ""
    status = {"state": "invalid configuration — planning blocked"}

    def __call__(self, messages, *, provider, model):
        raise ValueError("Invalid local planner settings")


@contextmanager
def local_response(port, path, body, timeout, control=None):
    # HTTPConnection uses the numeric address directly. Also limit total elapsed
    # time: the socket timeout alone restarts on every successful read.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    deadline = time.monotonic() + timeout
    try:
        conn.connect()
        sock = conn.sock

        def expire():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        if control is not None:
            control.bind(expire)
        timer = threading.Timer(max(0, deadline - time.monotonic()), expire)
        timer.daemon = True
        timer.start()
        try:
            conn.request("POST", path, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise ValueError("Local request refused")
                yield response
                if time.monotonic() >= deadline:
                    raise TimeoutError()
        finally:
            timer.cancel()
            if control is not None:
                control.bind(None)
    finally:
        conn.close()


def _request(port, path, body, timeout):
    with local_response(port, path, body, timeout) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Local response exceeded limits")
        return json.loads(raw.decode("utf8"))


class LocalCaller:
    def __init__(self, directory, provider, model, port=None, timeout=60, *,
                 max_iterations=3, max_model_calls=6, deadline_seconds=180):
        limits = (max_iterations, max_model_calls, deadline_seconds)
        if any(type(n) is not int or n < 1 for n in limits):
            raise ValueError("Positive thinking limits required")
        self.thinking_limits = tuple(min(n, cap) for n, cap in zip(limits, (5, 10, 300)))
        if provider not in ROUTES or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,127}", model):
            raise ValueError("Invalid local route")
        if "cloud" in model.lower() or SECRET_VALUE_RE.search(model) or "://" in model:
            raise ValueError("Local model name required")
        default_port, self.path = ROUTES[provider]
        self.port = default_port if port is None else port
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("Invalid local port")
        if type(timeout) not in (float, int) or not 0.05 <= timeout <= 120:
            raise ValueError("Invalid deadline")
        self.timeout = timeout
        self.provider, self.model = provider, model
        self.log = directory / "planner-calls.jsonl"
        self.status = dict(provider=provider, model=model, state="configured · untested")
        self._local = threading.local()

    def __call__(self, messages, *, provider, model):
        if (provider, model) != (self.provider, self.model):
            raise ValueError("Frozen route mismatch")
        ollama = provider == "ollama"
        options = dict(temperature=0, stop=["<|im_end|>", "<|endoftext|>"])
        body = dict(model=model, messages=messages, stream=False)
        if ollama:
            body.update(format="json", options=dict(options, num_predict=1024))
        else:
            body.update(**options, max_tokens=1024, response_format={"type": "json_object"})
        trace = self._local.trace = dict(provider=provider, model=model, parse="failed", repairs=0)
        start = time.monotonic()
        try:
            result = _request(self.port, self.path, body, self.timeout)
            if (result.get("model") != model or result.get("provider", provider) != provider
                    or result.get("error") or (ollama and result.get("done") is not True)):
                raise ValueError()
            usage = result if ollama else result.get("usage") or {}
            for key, name in (("input_tokens", "prompt_eval_count" if ollama else "prompt_tokens"),
                              ("output_tokens", "eval_count" if ollama else "completion_tokens")):
                if type(usage.get(name)) is int and usage[name] >= 0:
                    trace[key] = usage[name]
            choice = result if ollama else result["choices"][0]
            if choice.get("done_reason" if ollama else "finish_reason") == "length":
                return ""
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise ValueError()
        except Exception:
            raise ValueError("Local model offline or response mismatch") from None
        finally:
            trace["latency_ms"] = round((time.monotonic() - start) * 1000)
        try:
            _extract_strict_json_object(content)
        except (ValueError, RecursionError):
            return ""  # deterministic parser fallback, never interpret prose
        fenced = content.strip().startswith("```")
        trace.update(parse="repaired" if fenced else "clean", repairs=int(fenced))
        return content

    def plan(self, planner, goal, **kwargs):
        """Bind transport measurements to the final validated outcome."""
        self._local.trace = None
        try:
            result = planner.plan(goal, model_caller=self, **kwargs)
        except (TypeError, ValueError, RecursionError, OverflowError, AttributeError):
            result = planner._parked("invalid_plan", "Invalid local plan", self.provider, self.model)
        trace = self._local.trace
        if trace is None:
            return result
        fallback = result.get("source") == "deterministic_fallback"
        if result["status"] == "parked":
            # Never persist validation errors containing arbitrary model strings.
            result["park_reason"] = "Local planner parked: " + result["error_code"]
        if fallback or result.get("error_code") == "invalid_plan":
            trace["parse"] = "failed"
        trace.update(fallback=fallback, outcome=result["status"], error=result.get("error_code"),
                     timestamp=int(time.time()))
        offline = fallback or trace["parse"] == "failed" or result.get("error_code") == "provider_mismatch"
        self.status = dict(trace, state="local model offline — deterministic mode" if offline else "online")
        try:
            self.record_call(trace)
        except OSError:
            result = planner._parked("audit_failed", "Planner log unavailable",
                                     self.provider, self.model)
            self.status = dict(trace, state="log unavailable · parked")
        result["trace"] = trace
        return result

    def record_call(self, trace):
        """Durable, body-free transport measurements shared by both planning paths."""
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf8") as f:
            f.write(json.dumps(trace) + "\n")
            f.flush()
            os.fsync(f.fileno())
