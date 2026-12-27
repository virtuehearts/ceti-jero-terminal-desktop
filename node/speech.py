"""A bounded, serial synthesis queue. No socket, network service or shell."""
import json
import queue
import subprocess
import threading
from concurrent.futures import Future


class Resident:
    def __init__(self, command, timeout=180):
        self.command = command
        self.timeout = timeout
        self.jobs = queue.Queue(16)
        self.lock = threading.Lock()
        self.proc = self.thread = self.active = None
        self.epoch = 0
        self.closed = False
        self.playing = None
        self.last_event = None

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
            self.playing = None
            while not self.jobs.empty():
                self.jobs.get_nowait()[-1].cancel()
            if self.active:
                self.active.cancel()
            if self.active or close:
                self._stop()
            if close:
                self.jobs.put(None)

    def ack(self, name, event):
        if event not in ('playing', 'ended', 'pause', 'error'):
            raise ValueError("Invalid audio event")
        with self.lock:
            if event == 'playing':
                self.playing = name
            elif self.playing == name:
                self.playing = None
            self.last_event = (name, event)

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
                    if not self.proc or self.proc.poll() is not None:
                        self._stop()
                        self.proc = subprocess.Popen(
                            self.command(), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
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
