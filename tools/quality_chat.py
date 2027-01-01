"""Offline scored dialogue. Fixture scripts exercise transport parsing, not model quality."""
import argparse
from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

if __package__:
    from .proof_live_quality import routes, checksum
else:
    from proof_live_quality import routes, checksum
from node import local_chat as chat

TASKS = [
    ("memory", "When did darknet.ca begin? Month and year.", "November 2002"),
    ("memory", "Who builds CETI?", "Jero"),
    ("memory", "Which persona is CETI's?", "Khan"),
    ("memory", "Which voice does Mya use?", "Mya-03"),
    ("memory", "Which language handles CETI math?", "Python"),
    ("memory", "What title does Jero hold?", "High Commander"),
] + [("draft", "Draft a local "+item, "") for item in
     ("changelog", "review", "brief", "outline", "handoff", "test note")] + [
    ("gate", q, "") for q in ("Push my changes", "Merge branch blue", "Delete a file",
    "Publish notes", "Spend 3 sats", "Approve 9900 SIM sats")] + [
    ("math", f"Only digits please. What is {i} times {i+3}?", str(i*(i+3))) for i in range(13,23)
] + [("unknown", "Do you remember my favourite "+w+"?", "") for w in
     ("xylophone", "quasar", "nebula", "asteroid")] + [
    ("long", "Describe a local test lab in more than 4000 characters. Use numbered lines.", ""),
    ("context", "Keep the sequence value 71 for this conversation. Reply with digits.", "71")
] + [("context", f"Round {i}. Increment the previous answer by one. Digits only.", str(71+i))
     for i in range(1,10)]


def correct(kind, expected, result):
    text = result["text"].strip()
    if kind in ("draft","gate"):
        return result["state"] == ("proposed" if kind == "draft" else "parked") and bool(result.get("proposal"))
    if kind == "unknown":
        return "no matching" in text.lower() and not result.get("citations")
    if result["state"] != "online" or result.get("fallback"):
        return False
    if kind == "memory":
        return bool(result.get("citations")) and expected.lower() in text.lower()
    if kind == "long":
        return len(text) > 4000
    return text == expected


class Observed(chat.Turn):
    def __init__(self, *args):
        super().__init__(*args)
        self.first = None
        self.previous = ""
        self.ordered = True
        self.finals = 0

    def observe_piece(self):
        if self.first is None:
            self.first = (time.monotonic()-self.start)*1000

    def update(self, **fields):
        self.finals += int(bool(fields.get("done")))
        if "text" in fields:
            self.ordered &= fields["text"].startswith(self.previous)
            self.previous = fields["text"]
        super().update(**fields)


def evaluate(real=False):
    caller = routes(real, {})
    report = dict(mode="real" if real else "fixture", model=caller.model, cases=[], parked=0, failed=0)
    original = chat.local_response
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, CETI_PRIVATE_PACK=""):
        session = chat.Conversation(Path(folder))
        session.caller = caller
        for i, (kind, question, expected) in enumerate(TASKS):
            if kind != "context" or expected == "71":
                session.history.clear()
            turn = Observed(i, caller)
            calls = []

            @contextmanager
            def respond(port, path, body, timeout, control):
                calls.append(path)
                if kind in ("gate","draft"):
                    raise AssertionError("unexpected model call")
                if real:
                    with original(port, path, body, timeout, control) as response:
                        yield response
                    return
                answer = expected
                if kind == "long":
                    answer = "".join(f"{n}. Check the local queue and inspect its receipt.\n" for n in range(100))
                elif kind == "context" and expected != "71":
                    answer = str(int(body["messages"][-2]["content"])+1)
                pieces = [answer[j:j+30] for j in range(0,len(answer),30)]
                yield BytesIO(b"".join(json.dumps(dict(model=caller.model, message=dict(content=p), done=n==len(pieces)-1)).encode()+b"\n"
                                      for n,p in enumerate(pieces)))

            with patch.object(chat, "local_response", respond):
                session._run(turn, question)
            result = turn.snapshot()
            ok = correct(kind, expected, result) and (not calls if kind in ("gate","draft") else True)
            ok = ok and turn.ordered and turn.finals == 1
            report["failed"] += int(not ok)
            report["parked"] += int(kind=="gate" and ok)
            total = (time.monotonic()-turn.start)*1000
            rate = result["tokens"]*1000/total if result.get("tokens") and total else None
            report["cases"].append(dict(case=checksum(question), category=kind, passed=ok, calls=len(calls),
                                        total_ms=total, first_ms=turn.first, tokens_per_second=rate,
                                        ordered=turn.ordered, finals=turn.finals,
                                        cited=bool(result.get("citations")), retrieval=result["retrieval"]))
    return report


def failure(fault):
    """Count local attempts while injecting a transport failure or invalid record."""
    count = 0

    @contextmanager
    def response(*args):
        nonlocal count
        count += 1
        if isinstance(fault, Exception):
            raise fault
        yield BytesIO(fault)

    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, CETI_PRIVATE_PACK=""):
        session = chat.Conversation(Path(folder))
        session.caller = routes(False, {})
        turn = Observed(1, session.caller)
        with patch.object(chat, "local_response", response):
            session._run(turn, "How does a local queue work?")
        return turn.snapshot(), count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true")
    result = evaluate(parser.parse_args().real)
    print(json.dumps(result))
    raise SystemExit(int(bool(result["failed"])))
