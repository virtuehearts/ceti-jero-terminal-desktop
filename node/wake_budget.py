"""Wake budgets (Grok build round 4, assignment 2).

Every scheduled or event-driven wake carries hard caps — tool
calls, wall seconds, retries — enforced in the loop before work is
issued, plus a concise digest of what the wake did and why it
stopped. Budgets are data, not authority: they never elevate a
tier, approve a job, or sign anything. The owner raises them via
policy/schedule edits, never via model text.
"""

import time

DEFAULTS = {
    # Scheduled wake: heartbeat/scheduler tick.
    "scheduled": {"max_tool_calls": 8, "max_seconds": 120,
                  "max_retries": 2},
    # Event wake: approval needed, job done/failed.
    "event": {"max_tool_calls": 4, "max_seconds": 60,
              "max_retries": 1},
}


class WakeBudget:
    def __init__(self, kind="scheduled", *, max_tool_calls=None,
                 max_seconds=None, max_retries=None, clock=time.time):
        base = DEFAULTS.get(kind, DEFAULTS["scheduled"])
        self.kind = kind if kind in DEFAULTS else "scheduled"
        self.max_tool_calls = (base["max_tool_calls"]
                               if max_tool_calls is None
                               else int(max_tool_calls))
        self.max_seconds = (base["max_seconds"] if max_seconds is None
                            else float(max_seconds))
        self.max_retries = (base["max_retries"] if max_retries is None
                            else int(max_retries))
        if self.max_tool_calls < 0 or self.max_seconds < 0 \
                or self.max_retries < 0:
            raise ValueError("wake budget caps cannot be negative")
        self.clock = clock
        self.started_at = clock()
        self.tool_calls = 0
        self.tools_used = []
        self.proposals_staged = 0
        self._attempts = {}   # retry key -> attempts this wake
        self.retries_used = 0
        self.stopped_reason = None

    # -- enforcement ---------------------------------------------------
    def _elapsed(self):
        return max(0.0, self.clock() - self.started_at)

    def exhausted(self):
        if self.tool_calls >= self.max_tool_calls:
            return "tool-call budget"
        if self._elapsed() >= self.max_seconds:
            return "wall-clock budget"
        return None

    def charge_tool(self, name):
        """Charge one tool/proposal issuance. Returns False (and
        records the stop reason) when a cap would be exceeded —
        the caller must not issue the work."""
        why = self.exhausted()
        if why:
            self.stopped_reason = f"budget: {why}"
            return False
        self.tool_calls += 1
        self.tools_used.append(str(name))
        return True

    def charge_retry(self, key):
        """Identical work re-issued in one wake counts as a retry.
        First issuance is free; beyond max_retries it is refused."""
        attempts = self._attempts.get(key, 0)
        if attempts == 0:
            self._attempts[key] = 1
            return True
        if attempts > self.max_retries:
            self.stopped_reason = "budget: retry cap"
            return False
        self._attempts[key] = attempts + 1
        self.retries_used += 1
        return True

    def stage_proposal(self):
        self.proposals_staged += 1

    # -- digest ---------------------------------------------------------
    def digest(self, reason=None):
        """Concise structured record, written even on early stop."""
        stopped = reason or self.stopped_reason or "complete"
        return {
            "kind": self.kind,
            "caps": {"max_tool_calls": self.max_tool_calls,
                     "max_seconds": self.max_seconds,
                     "max_retries": self.max_retries},
            "tool_calls": self.tool_calls,
            "tools_used": list(self.tools_used),
            "proposals_staged": self.proposals_staged,
            "retries_used": self.retries_used,
            "seconds_used": round(self._elapsed(), 3),
            "reason_stopped": stopped,
            "budget_exceeded": stopped.startswith("budget"),
        }
