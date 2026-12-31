# Where Mya found a note

Choose the local Genesis chat route. Ask “When did darknet.ca start?” The Local context line lists the actual records selected for the turn. Home → Memory also shows the latest sources. These tags come from the desktop. They identify context supplied to chat and do not certify a generated answer or any reference the model types itself.

Genesis line numbers count public seed entries from one. Local paths count file lines from one. A heading identifies the section and an ISO date identifies a dated entry. Undated entries have no invented date. A source label grants no authority. The model sees up to five excerpts of 240 characters each as untrusted data. Only the user's original question can initiate a proposal.

Chat searches the start of MEMORY.md and up to 20 recent Markdown filenames in memory/ (65,536 characters per file). It uses transient SQLite FTS5, keyword overlap and eligible local vector hits. Vector requires a selected current excerpt matching a non-fixture hit of at least 0.55. Without an index it tries the first six filtered curated excerpts. A low score, stale snippet or unavailable embedding service leaves the badge at fts-fallback. The text filter is a precaution. Keep sensitive data out of notes.

## Conflicts and review

Use short, explicit facts under a stable heading. For example, under Studio keep one line per observation.

    2026-01-01 Observatory: blue
    2026-12-01 Observatory: cyan

The same field under the same heading with different values produces a two-source answer without asking the chat model to resolve it. A later ISO date wins. Dated entries precede undated ones and later lines break ties. Field separators are a colon, equals sign or “ is ”. This does not resolve arbitrary contradictions in prose.

Open Home → Memory → Review local notes. Suggestions do not change MEMORY.md. Choose Archive on a short curated entry and check the exact text in the native desktop dialog. Cancel leaves the file alone. Restore also requires confirmation. Restore works in reverse order while file hashes match. Genesis and daily notes cannot be archived here. Signed receipts under node-state/memory-receipts include the original line in plain text. Keep them local. Archiving is reversible, not secure erasure. It does not remove earlier transcripts or backups.

## Private local pack

On the desktop, prepare a list of 1–100 non-sensitive, single-line strings, each at most 240 characters. Use the existing desktop identity locally. The following illustrates the format with a synthetic note. The variable identity is the already loaded identity and destination is a new absolute path outside all repositories, the release and the node runtime.

    import json
    from node.memory_review import canonical
    body = ["Observatory: cyan"]
    signature = identity.sign(canonical(b"private", body))
    with destination.open("x", encoding="utf8") as output:
        json.dump(dict(body=body, signature=signature), output)

Use the .myapack extension, at most 65,536 bytes. Set CETI_PRIVATE_PACK for this desktop process to that path. The desktop verifies the signature against its own identity before use on every local chat recall. It reads in place and tags matches private-local. The signature authenticates origin and provides no encryption. Use a local disk, never a synced directory or mounted share. Remove the setting and clear chat to unmount. No remote download or model-selected path is supported.

## Reproduce

Run python -m unittest discover -s tests -p test_memory_provenance.py from the checkout. For labelled browser fixtures use python tools/capture_memory.py with Playwright installed, the checkout and tests on PYTHONPATH, and CHROME pointing at Chromium.
