"""Render/chat model swapping on 6 GB VRAM (0.9).

Jero: run a 9B local model; when we image render, free the local
model for MOSS, then reload the local model. One GPU tenant at a
time: chat model (9B default, 4B fast fallback) XOR MOSS render.

State machine, deterministic and injected-IO so it is fully
testable without a GPU:
  chat-loaded -> unloading -> rendering -> reloading -> chat-loaded
  any failure -> failed (reload attempted once; error surfaced,
  never silently swallowed, chat model state stated honestly)

Queue packing: all waiting renders run under one unload/reload
cycle. A chat demand arriving between renders preempts the rest
of the batch (remaining renders stay queued for the next cycle).
"""

import threading
import time

STATES = ("chat-loaded", "unloading", "rendering", "reloading",
          "idle-unloaded", "failed")


class SwapOrchestrator:
    def __init__(self, unload, load, announce=None, clock=time.monotonic,
                 unload_timeout_s=30, load_timeout_s=240):
        self._unload = unload
        self._load = load
        self._announce = announce or (lambda msg: None)
        self._clock = clock
        self.unload_timeout_s = unload_timeout_s
        self.load_timeout_s = load_timeout_s
        self.state = "idle-unloaded"
        self.loaded_model = None
        self.last_error = ""
        self.cycles = 0
        self._gpu_lock = threading.RLock()  # one GPU tenant (Gemini #1)
        self.swaps = 0

    def status(self):
        return {"state": self.state, "loaded_model": self.loaded_model,
                "last_error": self.last_error, "cycles": self.cycles,
                "swaps": self.swaps}

    def label(self):
        if self.state == "chat-loaded":
            return f"{self.loaded_model} loaded · GPU: chat"
        if self.state == "rendering":
            return "rendering · chat model unloaded, MOSS has the GPU"
        if self.state in ("unloading", "reloading"):
            return f"{self.state} chat model…"
        if self.state == "failed":
            return f"swap failed: {self.last_error}"
        return "no chat model loaded · GPU free"

    def ensure_chat(self, model):
        with self._gpu_lock:
            return self._ensure_chat(model)

    def _ensure_chat(self, model):
        """Load `model` for chat if not already resident. Explicit
        selection only — switching models is the caller's choice."""
        if self.state == "chat-loaded" and self.loaded_model == model:
            return self.status()
        if self.state == "rendering":
            raise RuntimeError("render in progress; chat waits for the "
                               "batch boundary")
        self._transition_load(model)
        return self.status()

    def _transition_load(self, model):
        self.state = "reloading"
        started = self._clock()
        try:
            self._load(model)
        except Exception as exc:
            self.state = "failed"
            self.loaded_model = None
            self.last_error = f"load {model}: {exc}"
            self._announce(f"Chat model failed to load: {exc}")
            raise
        if self._clock() - started > self.load_timeout_s:
            self.state = "failed"
            self.last_error = f"load {model} exceeded timeout"
            raise TimeoutError(self.last_error)
        self.state = "chat-loaded"
        self.loaded_model = model
        self.last_error = ""
        self.swaps += 1

    def run_renders(self, render_fns, chat_model=None, chat_demand=None):
        with self._gpu_lock:
            return self._run_renders(render_fns, chat_model, chat_demand)

    def _run_renders(self, render_fns, chat_model=None, chat_demand=None):
        """Run a batch of renders under one swap cycle.

        render_fns: list of callables, each returns a result.
        chat_model: model to reload warm after the batch (the one
        that was loaded, or an explicit choice). None = stay
        unloaded (render-max).
        chat_demand: callable returning True when a chat message is
        waiting; checked between renders, preempts the batch tail.
        Returns {results, deferred, reloaded}.
        """
        was_loaded = self.loaded_model if self.state == "chat-loaded" \
            else None
        reload_model = chat_model if chat_model is not None else was_loaded
        results, deferred = [], 0
        try:
            if was_loaded:
                self.state = "unloading"
                self._announce(
                    f"Freeing the GPU — unloading {was_loaded} for "
                    f"{len(render_fns)} render(s). I'll reload her after.")
                started = self._clock()
                self._unload()
                if self._clock() - started > self.unload_timeout_s:
                    raise TimeoutError("unload exceeded timeout")
                self.loaded_model = None
                self.swaps += 1
            self.state = "rendering"
            for i, fn in enumerate(render_fns):
                if i and chat_demand is not None and chat_demand():
                    deferred = len(render_fns) - i
                    self._announce(
                        "Chat is waiting — pausing the render batch, "
                        f"{deferred} render(s) stay queued.")
                    break
                results.append(fn())
        except Exception as exc:
            self.state = "failed"
            self.last_error = str(exc)
            self._announce(f"Render swap failed: {exc}")
            # Failure recovery: try to bring chat back warm so Mya
            # is never left model-less without saying so.
            if reload_model:
                try:
                    self._transition_load(reload_model)
                except Exception:
                    pass  # state stays failed, error already surfaced
            raise
        self.cycles += 1
        reloaded = None
        if reload_model:
            self._announce(f"Renders done — reloading {reload_model}.")
            self._transition_load(reload_model)
            reloaded = reload_model
        else:
            self.state = "idle-unloaded"
        return {"results": results, "deferred": deferred,
                "reloaded": reloaded}
