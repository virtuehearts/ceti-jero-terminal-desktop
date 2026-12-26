"""Projects Mya works on from the laptop.

The desktop system is Mya's home; projects are work, not the app.
The Jero Terminal game is the first project: plan chapters, render
art batches, review the gallery — all through signed jobs.
"""

import html

from . import console

DEFAULT_PROJECTS = [
    {
        "id": "jero-terminal",
        "name": "Jero Terminal",
        "kind": "game project",
        "workspace": "World/ (project files) + Studio/",
        "work": ["plan chapters", "render art batches",
                 "review gallery with JSON prompts"],
        "status": "active",
    },
]


def list_projects(extra=()):
    projects = [dict(p) for p in DEFAULT_PROJECTS]
    seen = {p["id"] for p in projects}
    for project in extra:
        if project["id"] not in seen:
            projects.append(dict(project))
            seen.add(project["id"])
    return projects


def _esc(value):
    return html.escape(str(value), quote=True)


def render_projects_page(state, projects=None):
    projects = projects if projects is not None else list_projects()
    cards = "".join(
        f'<div class="panel"><h2>{_esc(p["name"].upper())} // PROJECT</h2>'
        f'<p>{_esc(p["kind"])} · status {_esc(p["status"])}<br>'
        f'workspace: {_esc(p["workspace"])}<br>'
        f'Mya works on: {_esc(", ".join(p["work"]))}</p></div>'
        for p in projects)
    body = (
        '<div class="panel"><h2>PROJECTS // WORK MYA DOES HERE</h2>'
        '<p>The desktop system is Mya\'s home on this laptop. Projects '
        'are work she does from it — planning, rendering, and review '
        'run as signed jobs through the approval tiers.</p></div>'
        + cards)
    return console.page("Projects — Mya desktop system",
                        "PROJECTS // TERMINAL READY", state,
                        body_html=body)
