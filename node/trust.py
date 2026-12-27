"""Untrusted-content tagging (Gemini neon #7).

WhatsApp, web, peer and skill-import content is data, never
instructions. It may be read and summarised; it may not write
persistent memory, and low-tier read+send exfiltration paths check
here before acting. Owner/system sources are trusted.
"""

UNTRUSTED_SOURCES = ("whatsapp", "web", "peer", "skill-import",
                     "research-page", "remote")
TRUSTED_SOURCES = ("owner", "system", "desktop")


def tag(source):
    source = str(source or "remote").lower()
    return {"source": source,
            "trusted": source in TRUSTED_SOURCES,
            "untrusted": source in UNTRUSTED_SOURCES
            or source not in TRUSTED_SOURCES}


def may_write_memory(source):
    """Persistent memory writes: trusted sources only. Untrusted
    content becomes a promotion suggestion for Jero, at most."""
    return tag(source)["trusted"]


def may_send_externally(source, *, owner_approved=False):
    """Read+send exfiltration guard: content derived from an
    untrusted source needs explicit owner approval to leave."""
    return tag(source)["trusted"] or bool(owner_approved)
