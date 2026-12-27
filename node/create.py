"""Creation-ready quick-create composer (0.9.9).

One tap from the workbench (Desktop full) or Android lite subset
composes a signed job with sane defaults — render batch on the
jtpixel + MOSS-uncensored stack, story chapter, music track, dev
task, research — and sends it local (signed dispatch) or over the
CETI router to the laptop host. Results return as signed result
envelopes; gallery sidecars carry the envelope hash as before.

Templates never widen tiers: publish/spend/destructive are not
quick-create kinds, R-rated story stays local-only adults-only,
cloud routes name provider + model explicitly.
"""

from . import envelope as envelope_mod

# kind -> template defaults. Android lite gets the subset flagged.
TEMPLATES = {
    "render_batch": {
        "label": "Render batch (jtpixel + MOSS)",
        "job_type": "render_batch", "android": True,
        "defaults": {
            "images": 4, "width": 512, "height": 512,
            "model": "moss-image-uncensored-q8",
            "loras": [{"name": "jtpixel-style", "weight": 1.0},
                      {"name": "moss-uncensored", "weight": 1.0}],
            "project": "jero-terminal",
        },
        "cost": {"images": 4, "gpu_hours": 0.5},
        "text_field": "prompt",
    },
    "story_chapter": {
        "label": "Story chapter",
        "job_type": "story_edit", "android": True,
        "defaults": {"project": "jero-terminal", "rating": "canon",
                     "provider": "local"},
        "cost": {},
        "text_field": "brief",
    },
    "music_track": {
        "label": "Music track (CETI sound engine)",
        "job_type": "custom", "android": True,
        "defaults": {"kind": "music_track", "engine": "plantlab-detuned",
                     "tracks": 1},
        "cost": {},
        "text_field": "mood",
    },
    "dev_task": {
        "label": "Dev task (mya/* branch)",
        "job_type": "dev_task", "android": True,
        "defaults": {"project": "jero-terminal", "branch_prefix": "mya/"},
        "cost": {},
        "text_field": "task",
    },
    "research": {
        "label": "Research brief",
        "job_type": "research", "android": True,
        "defaults": {"minutes": 15},
        "cost": {"minutes": 15},
        "text_field": "topic",
    },
    "web_research": {
        "label": "Web research (public, sourced)",
        "job_type": "web_research", "android": True,
        "defaults": {"mode": "search", "minutes": 30, "vm": False},
        "cost": {"minutes": 30}, "text_field": "query",
    },
    "youtube_research": {
        "label": "YouTube research (metadata/transcript)",
        "job_type": "web_research", "android": True,
        "defaults": {"mode": "youtube", "minutes": 30, "vm": False},
        "cost": {"minutes": 30}, "text_field": "url",
    },
    "media_edit": {
        "label": "Media edit (ffmpeg)",
        "job_type": "media_edit", "android": False,
        "defaults": {"op": "convert", "minutes": 30},
        "cost": {"minutes": 30}, "text_field": "input",
    },
    "html_edit": {
        "label": "HTML edit + preview",
        "job_type": "html_edit", "android": False,
        "defaults": {}, "cost": {}, "text_field": "path",
    },
    "image_edit": {
        "label": "Image edit (MOSS)",
        "job_type": "image_edit", "android": False,
        "defaults": {"op": "img2img",
                     "loras": [{"name": "jtpixel-style", "weight": 1.0},
                               {"name": "moss-uncensored",
                                "weight": 1.0}]},
        "cost": {"gpu_hours": 0.25},
        "text_field": "prompt",
    },
}


def templates(android=False):
    return [{"kind": kind, "label": t["label"],
             "job_type": t["job_type"], "defaults": t["defaults"]}
            for kind, t in TEMPLATES.items()
            if not android or t["android"]]


def compose(identity, kind, text, overrides=None, now=None):
    """Compose a signed quick-create envelope from a template."""
    if kind not in TEMPLATES:
        raise ValueError(
            f"unknown quick-create kind {kind!r}; "
            f"choose from {sorted(TEMPLATES)}")
    text = (text or "").strip()
    if not text:
        raise ValueError("quick-create needs a prompt/brief/topic")
    template = TEMPLATES[kind]
    payload = dict(template["defaults"])
    payload[template["text_field"]] = text
    payload["quick_create"] = kind
    if overrides:
        payload.update(overrides)
    if kind == "story_chapter" and payload.get("rating") == "r_rated":
        # Adults-only, local-only: never cloud, never auto-publish.
        payload["provider"] = "local"
        payload["adults_only"] = True
        payload.pop("external_publish", None)
    cost = dict(template["cost"])
    if kind == "render_batch":
        cost["images"] = int(payload.get("images") or cost["images"])
    return envelope_mod.make_envelope(
        identity, template["job_type"], payload, cost=cost, now=now)


def quick_create_local(identity, dispatch, kind, text,
                       overrides=None, handler=None, now=None):
    """Compose + submit through signed dispatch on this node."""
    from .remote import RemoteJobs
    envelope = compose(identity, kind, text, overrides, now=now)
    jobs = RemoteJobs(dispatch)
    result = jobs.submit(envelope, handler=handler, now=now)
    result["kind"] = kind
    return result


def quick_create_remote(identity, router_client, peer_public_key_hex,
                        kind, text, overrides=None, now=None):
    """Compose + relay to the laptop host over the CETI router."""
    envelope = compose(identity, kind, text, overrides, now=now)
    sent = router_client.send_envelope(peer_public_key_hex, envelope)
    return {"kind": kind, "hash": envelope["envelope_hash"], **sent}
