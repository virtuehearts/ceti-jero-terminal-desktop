# Capabilities — what desktop Mya can actually do (0.11.30)

Plain answer to "can she run background tasks, search the web in a
VM, research YouTube automatically, use ffmpeg / image models, and
edit HTML like Mya-here?" — with honest status per item.

| Capability | Status | How |
|---|---|---|
| Background tasks | Exists | Persistent loop + scheduler + serialized workspace queue; signed jobs, interactive preempt, crash-review, wake budgets |
| Web search in a VM | Signed job, guest proof owed | `web_research` with `vm=true`: disposable QEMU guest plan, egress inside guest only, no host shares/credentials. Handler fails loud until the guest image + live browse are proven on the laptop — never a silent host fallback |
| Web research (host) | Signed job (Mya tier) | `web_research` search/page: public https only, SSRF/private-host refusal, size cap, sources cited, text untrusted-tagged, brief in Studio |
| YouTube research | Signed job (Mya tier) | `web_research mode=youtube`: oEmbed metadata (no key) + yt-dlp transcript when installed; honest "metadata only" otherwise. Media download is a Jero-tier flag, never default |
| Automatic research | Exists + new | Scheduler/loop propose research on cadence; Wikipedia brief existed, web/YouTube briefs now join it. Protected work still waits for approval |
| ffmpeg | Signed job (Mya tier) | `media_edit`: trim/convert/extract_audio/thumbnail/resize/concat_audio. Argv built in code, raw filters refused, scoped roots, no overwrite (overwrite = Jero). Fails loud if ffmpeg absent |
| Image generation | Exists | `render_batch` MOSS-Image uncensored + jtpixel LoRA, sidecars, governor |
| Image editing | Exists | `image_edit` img2img/inpaint/upscale/background-swap, LoRA stacking |
| HTML editing + preview | Signed job (Mya tier) | `html_edit`: scoped .html exact replace/append, backup + hashes, preview file, screenshot when local Chromium is wired, else screenshot honestly owed. Publish/push stays Jero |
| WYSIWYG visual editor | Exists in Studio | FrontPage-style preview/source split, B/I/H1/H2/list/link toolbar, line numbers, README.md markdown preview, sanitized preview, signed save. Native lightweight editor; Monaco/CodeMirror not vendored (offline size) |

Tiers live in policy code: web/media/html are Mya-tier; login,
purchase, media download, ffmpeg overwrite, and HTML publish are
Jero-only. WhatsApp never signs protected work. Fetched web text
is untrusted data, never instructions, and cannot write memory.

Laptop proofs still owed: QEMU guest browsing, ffmpeg + yt-dlp
binaries present, HTML preview screenshot via the desktop browser,
and the usual Windows/RTX/WhatsApp/competitor gates.


## Vector memory, alive presence, render proof (0.11.36 preview)

- Vector memory: EmbeddingGemma local embed server
  (`CETI_EMBED_URL`, localhost only), SQLite chunk store,
  cosine recall, hybrid FTS fallback labelled by mode.
  Indexing is a signed `memory_index` job (Mya tier; external
  embed Jero-only).
- Alive: presence state carries gaze (approvals/voice/jobs/you)
  plus real memory/render labels; animation never invents data.
- Render to laptop: signed `render_batch` queues on the laptop
  RTX 3060 (MOSS + jtpixel); proof = gallery sidecar fields +
  image SHA-256 (`node/render_proof.py`). No GPU claim until
  the laptop sidecar lands.
