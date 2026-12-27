"""WYSIWYG + code editor backend (0.11.28).

FrontPage/Dreamweaver-style visual editing without a heavy vendored
editor: Monaco/CodeMirror would add megabytes and a build chain to
an offline single-file UI, so the editor is native — contenteditable
preview iframe, formatting toolbar, source textarea with line
numbers, split sync. This module is the safe server side: markdown
rendering for README-style files, preview sanitizing (scripts and
event handlers never run in the preview), and signed-save writes
with backup + hashes. Publishing stays Jero-tier elsewhere.
"""
import hashlib
import html as html_mod
import re
from pathlib import Path

EDIT_EXTS = {".html", ".htm", ".md", ".txt", ".py", ".js", ".css",
             ".json", ".rpy", ".aiml", ".csv"}
MAX_BYTES = 500_000

def mode_for(name):
    ext = Path(str(name or "")).suffix.lower()
    if ext in (".html", ".htm"):
        return "wysiwyg"
    if ext == ".md":
        return "markdown"
    return "code"

def sanitize_preview(markup):
    """Strip anything executable from preview HTML. The source file
    is untouched; only the rendered preview is sanitized."""
    out = re.sub(r"(?is)<(script|iframe|object|embed|form)\b.*?</\1>",
                 "", str(markup or ""))
    out = re.sub(r"(?is)<(script|iframe|object|embed|link|meta)\b[^>]*>",
                 "", out)
    out = re.sub(r"(?i)\son\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", out)
    out = re.sub(r"(?i)(href|src)\s*=\s*([\"'])\s*javascript:[^\"']*\2",
                 r"\1=\2#\2", out)
    return out

def _inline(text):
    text = html_mod.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+)\)",
                  r'<a href="\2">\1</a>', text)
    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)",
                  r'<span>[image: \1]</span>', text)
    return text

def markdown_to_html(markdown):
    """Small safe markdown subset for README preview: headings,
    lists, code fences, tables-as-pre, paragraphs. Raw HTML in the
    markdown is escaped, never executed."""
    lines = str(markdown or "").splitlines()
    out, in_code, in_list = [], False, False
    for line in lines:
        if line.strip().startswith("```"):
            out.append("</code></pre>" if in_code else "<pre><code>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html_mod.escape(line))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            if in_list:
                out.append("</ul>"); in_list = False
            level = len(m.group(1))
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
            continue
        m = re.match(r"^\s*[-*]\s+(.*)$", line)
        if m:
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{_inline(m.group(1))}</li>")
            continue
        if in_list:
            out.append("</ul>"); in_list = False
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                continue
            out.append("<div>" + " · ".join(_inline(c) for c in cells)
                       + "</div>")
            continue
        if line.strip():
            out.append(f"<p>{_inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)

def preview_html(name, content):
    mode = mode_for(name)
    if mode == "wysiwyg":
        body = sanitize_preview(content)
        if "<body" not in body.lower():
            body = f"<body>{body}</body>"
        return body
    if mode == "markdown":
        return ("<body style='font-family:sans-serif;line-height:1.5'>"
                + markdown_to_html(content) + "</body>")
    return ("<body><pre>" + html_mod.escape(str(content or ""))
            + "</pre></body>")

def save_document(path, content, approved_roots, backup_dir=None):
    """Write an edited document inside approved roots with backup.
    Caller wraps this in signed dispatch (html_edit, local owner)."""
    target = Path(path).resolve()
    roots = [Path(r).resolve() for r in approved_roots]
    if not any(target == r or r in target.parents for r in roots):
        raise ValueError("path outside approved roots")
    if target.suffix.lower() not in EDIT_EXTS:
        raise ValueError(f"extension {target.suffix} not editable here")
    if ".git" in target.parts or target.name in ("identity.dat", ".env"):
        raise ValueError("protected path refused")
    data = str(content or "").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("document larger than editor cap (500 KB)")
    before = target.read_bytes() if target.exists() else b""
    backup_name = ""
    if before and backup_dir is not None:
        backup_dir = Path(backup_dir); backup_dir.mkdir(parents=True,
                                                         exist_ok=True)
        digest = hashlib.sha256(before).hexdigest()[:12]
        backup = backup_dir / f"{target.stem}-{digest}{target.suffix}.bak"
        if not backup.exists():
            backup.write_bytes(before)
        backup_name = backup.name
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    return {"file": target.name, "mode": mode_for(target.name),
            "bytes": len(data), "backup": backup_name,
            "before_sha256": hashlib.sha256(before).hexdigest()[:16],
            "after_sha256": hashlib.sha256(data).hexdigest()[:16]}
