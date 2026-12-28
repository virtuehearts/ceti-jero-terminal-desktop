# Skills — Claude / OpenClaw compatible, custom-made (0.9.6)

Mya's skills live in `skills/<name>/SKILL.md` with frontmatter
(`name`, `description`, `version`, `triggers`, `permissions`) and
optional `scripts/`, `references/`, `assets/` folders.

## Import

From the Skills panel (Reference), import a folder or `.zip`:

- **Claude-style**: `<name>/SKILL.md` (or `SKILL.md` at the root),
  `allowed-tools` in frontmatter maps onto our permissions.
- **OpenClaw-style**: a workspace folder/zip containing
  `skills/<name>/SKILL.md`.

Imports are stored **inert and disabled**: nothing executes on
import, scripts are saved non-executable and run only through
signed jobs under the approval tiers, provenance (source, origin
format, sha256) is recorded in `provenance.json`, and the skill is
labelled unsigned until Jero approves it. Path traversal, symlinks,
oversized archives and secret-shaped text are refused.

## Permissions

Declared in frontmatter: `read`, `write`, `network`, `queue`,
`publish`, `spend`, `destructive`. Actions outside the declared
set are refused in code. Publish, spend and destructive always
need Jero's tap, whatever a skill declares.

## Custom skills

Create from the Skills panel: name, description, triggers,
permissions, steps — or leave steps blank and Mya drafts them from
the description. New skills are versioned, node-signed when an
identity exists, trial-run dry (validation + permission check,
nothing executes), and wait disabled for Jero's first approval.
Refinements archive the prior version; rollback restores it.

## Export

Export produces a Claude-compatible zip (`<name>/SKILL.md` plus
scripts/references/assets) that re-imports cleanly here or
elsewhere.

## Bundled pack (13)

render-batch, renpy-scene, kaggle-launch, x-post-draft,
research-brief, code-review, music-track, story-chapter,
image-edit, whatsapp-briefing, github-pr-review, queue-triage,
node-b (hire/earn on the agent gig marketplace; spend is Jero-tier).
All own-written for CETI; no copied skill text.
