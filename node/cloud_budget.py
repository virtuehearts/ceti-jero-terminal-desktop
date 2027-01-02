"""Local cumulative USD ceiling. No prices, allowance or automatic reset shipped."""
from contextlib import closing
from decimal import Decimal
import json
import sqlite3


def units(value, scale):
    if type(value) not in (Decimal, int) or not 0 < value <= 10**9:
        raise ValueError
    numerator, denominator = value.as_integer_ratio()
    amount, remainder = divmod(numerator * scale, denominator)
    if remainder:
        raise ValueError
    return amount


def reserve(folder, job):
    """Serialize paid calls. A crash or unknown bill requires reconciliation."""
    payload = job["payload"]
    provider, model = payload["provider"], payload["model"]
    try:
        config = json.loads((folder / "cloud.json").read_text("utf8"), parse_float=Decimal)
        ceiling = units(config["ceiling_usd"], 10**9)
        price = config["prices"][provider][model]
        if price["verified"] is not True:
            raise ValueError
        # USD per million tokens -> integer nano-USD per token.
        incoming, outgoing = (units(price[k], 1000) for k in ("input", "output"))
    except (OSError, ArithmeticError, ValueError, KeyError, TypeError):
        raise ValueError("Cloud parked. Set a valid Jero ceiling and verified model prices.") from None
    output = payload["max_tokens"]
    estimate = (job["cost"]["estimated_tokens"] - output) * incoming + output * outgoing
    ref = job["envelope_hash"]
    with closing(sqlite3.connect(folder / "cloud.sqlite")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS charges(
            ref TEXT PRIMARY KEY, provider TEXT, model TEXT, digest TEXT,
            estimate INTEGER, actual INTEGER, sent INTEGER DEFAULT 0,
            input_rate INTEGER, output_rate INTEGER, prompt INTEGER, completion INTEGER)""")
        spent, unresolved = db.execute(
            "SELECT coalesce(sum(actual),0), count(*)-count(actual) FROM charges").fetchone()
        if unresolved:
            raise ValueError("Cloud parked. Reconcile the previous unresolved charge.")
        if estimate > ceiling - spent:
            raise ValueError("Cloud parked. Estimate exceeds remaining dollar ceiling.")
        db.execute("""INSERT INTO charges(ref,provider,model,digest,estimate,input_rate,output_rate)
                      VALUES(?,?,?,?,?,?,?)""",
                   (ref, provider, model, payload["request_hash"], estimate, incoming, outgoing))
    return ref, provider, model, estimate, incoming, outgoing


def settle(folder, reservation, detail):
    ref, provider, model, estimate, incoming, outgoing = reservation
    usage = detail.get("usage")
    if not isinstance(usage, dict) or (detail.get("provider"), detail.get("model")) != (provider, model):
        raise ValueError("Cloud parked. Verify provider route and usage before further spending.")
    prompt, completion = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if any(type(n) is not int or not 0 <= n <= 10**9 for n in (prompt, completion)):
        raise ValueError("Cloud parked. Reconcile missing or invalid token usage.")
    actual = prompt * incoming + completion * outgoing
    with closing(sqlite3.connect(folder / "cloud.sqlite")) as db, db:
        if db.execute("""UPDATE charges SET actual=?, prompt=?, completion=?, sent=1
                         WHERE ref=? AND actual IS NULL""",
                      (actual, prompt, completion, ref)).rowcount != 1:
            raise ValueError("Cloud parked. Verify charge history.")
    detail.update(estimated_nano_usd=estimate, actual_nano_usd=actual,
                  prompt_tokens=prompt, completion_tokens=completion)
