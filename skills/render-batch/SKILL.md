---
name: render-batch
description: Queue a MOSS render batch with jtpixel LoRA and gallery sidecars
version: 1
triggers: [render batch, queue renders]
permissions: [read, write, queue]
---

Plan prompts, queue as signed render_batch job, check gallery sidecars
record prompt/seed/model/LoRA. Batch within hardware preset; never
publish without Jero tap.
