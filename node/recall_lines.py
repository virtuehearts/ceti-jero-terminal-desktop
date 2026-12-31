"""One bounded, line-addressed context for desktop chat."""
from contextlib import closing
from datetime import date
import re
import sqlite3

from .genesis_seed import SEED_LINES

DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
FACT = re.compile(r"^(.{2,60}?)(?:\s*[:=]\s*|\s+is\s+)(.+)$", re.I)
IGNORE = set("what who how why when where which has was does have did remember recall tell know memory about from the you are".split())


def dated(text):
    match = DATE.search(text)
    if match:
        try:
            return date.fromisoformat(match[0]).isoformat()
        except ValueError:
            pass
    return None


def lines(root, sensitive, private=()):
    for i, text in enumerate(SEED_LINES, 1):
        if not sensitive(text):
            yield dict(text=text[:240], trust="seed", source="Genesis", section="",
                       line=i, date=None)
    for i, text in enumerate(private, 1):
        if not sensitive(text):
            yield dict(text=text[:240], trust="private-local", source="Local pack",
                       section="signed", line=i, date=dated(text))
    folder = root / "memory"
    paths = [root / "MEMORY.md"]
    if folder.is_dir() and not folder.is_symlink():
        paths += sorted(folder.glob("*.md"), reverse=True)[:20]
    for path in paths:
        if (path.is_symlink() or not path.is_file() or sensitive(path.name)
                or path.name == "promotion-suggestions.md" or len(path.name) > 72):
            continue
        try:
            with path.open(encoding="utf8") as f:
                rows = f.read(65536).splitlines()
        except (OSError, UnicodeError):
            continue
        section = ""
        trust = "curated" if path.parent == root else ("daily" if dated(path.name)
                                                      else "retrieved-untrusted")
        for i, line in enumerate(rows, 1):
            if line.startswith("#"):
                section = "" if sensitive(line) else line.strip("# ")[:48]
                continue
            text = line.strip().removeprefix("- ")
            if (not text or text in SEED_LINES or text.startswith("<!--")
                    or "[suggestion only]" in text or sensitive(text)):
                continue
            yield dict(text=text[:240], source=path.relative_to(root).as_posix(),
                       trust=trust, line=i, section=section,
                       date=dated(text) or dated(section) or dated(path.name))


def fact(row):
    text = DATE.sub("", row["text"]).strip(" []-()·")
    match = FACT.match(text)
    if match and not re.search(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.)", match[2]):
        return ((row["section"].casefold(), match[1].strip().casefold()),
                match[2].strip(". ").casefold())
    return None, None


def rank(rows, words, hits):
    # Ephemeral FTS avoids stale archived lines and indexing private files on disk.
    time_query = "when" in words or "start" in words
    if "rules" in words:
        words = words | {"protected", "work"}
    words = sorted(words - IGNORE, key=lambda w: (-len(w), w))[:8]
    lexical = set()
    if words:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE notes USING fts5(body)")
            db.executemany("INSERT INTO notes(rowid,body) VALUES (?,?)",
                           ((i, r["text"]+" "+r["section"]) for i, r in enumerate(rows)))
            query = " OR ".join(f'"{w}"' for w in words)
            lexical = {n for n, in db.execute("SELECT rowid FROM notes WHERE notes MATCH ?", (query,))}
    scored, groups = [], {}
    for i, row in enumerate(rows):
        key, value = fact(row)
        if key and row["trust"] == "curated":
            groups.setdefault(key, []).append((row, value))
        # Require a live source match. A stale vector snippet is never evidence.
        vector = max((h["score"] for h in hits if not h.get("fixture")
                      and h["score"] >= .55 and h["path"].replace("\\", "/") == row["source"]
                      and row["text"] in h["snippet"]), default=0)
        if i not in lexical and not vector:
            continue
        terms = set(re.findall(r"[a-z0-9_]+", (row["text"]+" "+row["section"]).lower()))
        boost = {"seed": .3, "curated": .25, "private-local": .15}.get(row["trust"], 0)
        if time_query and re.search(r"\b(?:19|20)\d{2}\b", row["text"]):
            boost += 1.1
        scored.append((len(terms.intersection(words)) + boost + vector, vector, row))
    selected, conflicts, vectors = [], [], set()
    for _, vector, row in sorted(scored, key=lambda x: -x[0]):
        if vector:
            vectors.add((row["source"], row["line"]))
        group = groups.get(fact(row)[0], []) if row["trust"] == "curated" else []
        if len({v for _, v in group}) > 1:
            ordered = sorted(group, key=lambda t: (t[0]["date"] or "", t[0]["line"]), reverse=True)
            newest, current = ordered[0]
            previous = next(r for r, v in ordered if v != current)
            if newest not in conflicts:
                conflicts.extend([newest, previous])
            continue
        if row not in selected:
            selected.append(row)
    notes = conflicts[:2] if conflicts else selected[:5]
    mode = "vector" if any((r["source"], r["line"]) in vectors for r in notes) else "fts-fallback"
    return mode, notes, bool(conflicts)


def citation(row):
    return f'{row["source"]}:{row["line"]} · {row["trust"]}' + ''.join(
        ' · ' + value for value in (row["section"], row["date"]) if value)
