"""A bounded, serial synthesis queue. No socket, network service or shell."""
import hashlib
import json
import os
import queue
import subprocess
import threading
from concurrent.futures import Future


class Resident:
    def __init__(self, command, timeout=180, *, admission=None):
        self.admission = admission
        self.last_budget = None
        self.command = command
        self.timeout = timeout
        self.jobs = queue.Queue(16)
        self.lock = threading.Lock()
        self.proc = self.thread = self.active = None
        self.epoch = 0
        self.closed = False
        self.playing = self.play_id = None
        self.last_event = None
        self._env_key = None

    def submit(self, text, output, env=None):
        future = Future()
        with self.lock:
            if self.closed:
                raise RuntimeError("Voice closed")
            try:
                self.jobs.put_nowait((self.epoch, text[:700], output, env, future))
            except queue.Full:
                raise RuntimeError("Voice queue full") from None
            if not self.thread:
                self.thread = threading.Thread(target=self._loop, daemon=True)
                self.thread.start()
        return future

    def _stop(self):
        p, self.proc = self.proc, None
        self._env_key = None
        if p:
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdin.close()
            # Reader thread closes stdout on EOF.

    def interrupt(self, close=False):
        with self.lock:
            self.closed |= close
            self.epoch += 1
            self.playing = self.play_id = None
            while not self.jobs.empty():
                self.jobs.get_nowait()[-1].cancel()
            if self.active:
                self.active.cancel()
            if self.active or close:
                self._stop()
            if close:
                self.jobs.put(None)

    def ack(self, name, event, clip_id=None):
        if event not in ('playing', 'ended', 'pause', 'error', 'interrupt'):
            raise ValueError("Invalid audio event")
        with self.lock:
            if event == 'playing':
                self.playing, self.play_id = name, clip_id
            elif self.playing == name and self.play_id == clip_id:
                self.playing = self.play_id = None
            else:
                return
            self.last_event = (name, event, clip_id)

    @staticmethod
    def _read(stream, replies):
        with stream:
            for line in stream:
                replies.put(line)
        replies.put(None)

    def _loop(self):
        while True:
            job = self.jobs.get()
            if job is None:
                return
            epoch, text, output, env, future = job
            try:
                with self.lock:
                    if epoch != self.epoch:
                        future.cancel()
                        continue
                    self.active = future
                    # env is overrides merged over os.environ. A
                    # changed override set (e.g. rotated HF token)
                    # respawns the resident child; an unchanged set
                    # reuses it. Never leave a stale token resident.
                    overrides = dict(env or {})
                    env_key = hashlib.sha256(json.dumps(overrides, sort_keys=True).encode()).hexdigest()
                    if self.proc and self.proc.poll() is None \
                            and env_key != self._env_key:
                        self._stop()
                    if self.admission:
                        cold = self.proc is None or self.proc.poll() is not None
                        self.last_budget = self.admission(cold)
                        if self.last_budget.get("allowed") is not True:
                            raise RuntimeError("Voice held for RAM headroom. Text remains available.")
                    if not self.proc or self.proc.poll() is not None:
                        self._stop()
                        child_env = dict(os.environ)
                        child_env.update(overrides)
                        child_env["CUDA_VISIBLE_DEVICES"] = ""
                        self.proc = subprocess.Popen(
                            self.command(), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=child_env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                        self._env_key = env_key
                        self.replies = queue.Queue()
                        threading.Thread(target=self._read,
                                         args=(self.proc.stdout, self.replies),
                                         daemon=True).start()
                    p, replies = self.proc, self.replies
                p.stdin.write((json.dumps([str(output), text]) + "\n").encode())
                p.stdin.flush()
                env = job = None
                answer = replies.get(timeout=self.timeout)
                if not answer or json.loads(answer) != str(output) or not output.is_file():
                    raise RuntimeError("Speech unavailable. Check Voice installation and model access.")
                with self.lock:
                    if not future.cancelled():
                        future.set_result(output)
            except Exception as exc:
                with self.lock:
                    self._stop()
                    if not future.cancelled():
                        future.set_exception(TimeoutError("Voice timed out")
                                             if isinstance(exc, queue.Empty) else exc)
            finally:
                with self.lock:
                    self.active = None
