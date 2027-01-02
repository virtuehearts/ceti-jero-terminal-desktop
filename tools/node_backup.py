"""Offline signed recovery file. Run as python -m tools.node_backup with Mya stopped."""
import argparse
import base64
import getpass
import json
import os
import sqlite3
import re
from contextlib import closing
from pathlib import Path
import tempfile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from node import envelope, identity
from node.ledger import Ledger

MAGIC = b"CETI-backup-v1\0"
FILES = ("node/policy.json", "node-state/ledger.jsonl", "node-state/schedules.json",
         "node-state/heartbeat.json", "node-state/sysop.json", "node-state/router-peers.json",
         "node-state/desktop-routes.json", "node-state/seen-nonces.json")
CLAIMS = "node-state/claims.sqlite"


def cipher(phrase, salt):
    if len(phrase) < 16:
        raise ValueError("Use a strong recovery passphrase of at least 16 characters")
    return AESGCM(Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(phrase.encode()))


def safe(root, name):
    path = root
    for part in Path(name).parts:
        path = path/part
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked backup path refused")
    return path


def export(root, home, archive, phrase):
    key = safe(home, "identity.dat")
    actor = identity.Identity.load(key)
    files = {}
    for name in FILES:
        path = safe(root, name)
        if path.exists():
            raw = path.read_bytes()
            for record in (raw.splitlines() if name.endswith(".jsonl") else [raw]):
                envelope._reject_secret_shaped(json.loads(record))
            files[name] = base64.b64encode(raw).decode()
    if not Ledger(root/FILES[1]).verify()[0]:
        raise ValueError("Ledger verification failed")
    claims = []
    path = safe(root, CLAIMS)
    if path.exists():
        with closing(sqlite3.connect(path.absolute().as_uri()+"?mode=ro", uri=True)) as db:
            claims = db.execute("SELECT proposer,nonce,ref FROM claims").fetchall()
        for proposer, nonce, ref in claims:
            if not (re.fullmatch(r"hub[a-f0-9]{12}", proposer) and
                    re.fullmatch(r"[a-f0-9]{16,64}", nonce) and re.fullmatch(r"[a-f0-9]{64}", ref)):
                raise ValueError("Invalid replay claim")
    body = dict(node=actor.node_id, files=files, claims=claims, seed=key.read_bytes().hex())
    body["signature"] = actor.sign(envelope.canonical(body))
    salt, nonce = os.urandom(16), os.urandom(12)
    sealed = cipher(phrase, salt).encrypt(nonce, envelope.canonical(body), MAGIC)
    with archive.open("xb") as stream:
        stream.write(MAGIC + salt + nonce + sealed)
    return actor.node_id


def restore(root, home, archive, phrase, expected):
    raw = archive.read_bytes()
    if not raw.startswith(MAGIC) or len(raw) < len(MAGIC)+44:
        raise ValueError("Invalid backup")
    data = raw[len(MAGIC):]
    try:
        body = json.loads(cipher(phrase, data[:16]).decrypt(data[16:28], data[28:], MAGIC))
    except InvalidTag:
        raise ValueError("Backup damaged or wrong passphrase") from None
    signature = body.pop("signature")
    seed = bytes.fromhex(body["seed"])
    actor = identity.Identity(int.from_bytes(seed, "big"))
    if (len(seed) != 32 or expected != actor.node_id or body["node"] != expected
            or not identity.verify(actor.public_key.hex(), envelope.canonical(body), signature)
            or not set(body["files"]) <= set(FILES)):
        raise ValueError("Wrong node or invalid signature")
    key = safe(home, "identity.dat")
    if key.exists() or any(safe(root, n).exists() for n in (*FILES[1:], CLAIMS)):
        raise ValueError("Restore requires a fresh installation")
    policy = safe(root, FILES[0])
    previous = policy.read_bytes() if policy.exists() else None
    if previous and any(json.loads(previous).get("trusted_approvers", {}).values()):
        raise ValueError("Existing approvers require review")
    files = {k: base64.b64decode(v, validate=True) for k,v in body["files"].items()}
    with tempfile.TemporaryDirectory() as tmp:
        ledger = Path(tmp)/"ledger"
        ledger.write_bytes(files.get(FILES[1], b""))
        if not Ledger(ledger).verify()[0]:
            raise ValueError("Invalid ledger")
        if body["claims"]:
            claims = Path(tmp)/"claims"
            with closing(sqlite3.connect(claims)) as db, db:
                db.execute("CREATE TABLE claims(proposer TEXT NOT NULL, nonce TEXT NOT NULL, "
                           "ref TEXT UNIQUE, PRIMARY KEY(proposer,nonce))")
                db.executemany("INSERT INTO claims VALUES(?,?,?)", body["claims"])
            files[CLAIMS] = claims.read_bytes()
    created = []
    try:
        for name, content in files.items():
            target = safe(root, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target == policy and previous is not None:
                policy.write_bytes(content)
            else:
                with target.open("xb") as stream:
                    created.append(target)
                    stream.write(content)
        home.mkdir(parents=True, exist_ok=True)
        with open(key, "xb", opener=lambda p,f: os.open(p,f,0o600)) as stream:
            created.append(key)
            stream.write(seed)
    except OSError:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        if previous is not None:
            policy.write_bytes(previous)
        raise
    return actor.node_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "restore"])
    parser.add_argument("archive", type=Path)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--expected-node")
    args = parser.parse_args()
    params = (Path.cwd(), args.home, args.archive, getpass.getpass("Recovery passphrase: "))
    if args.action == "export":
        print(export(*params))
    elif args.expected_node:
        print(restore(*params, args.expected_node))
    else:
        parser.error("Restore requires --expected-node")
