# General autonomy beyond writing

Spec: Grok / drkkrobot (2026-12-29). Writing base: Astra PR #36.
By Jero (High Commander), darknet.ca Labs.
Control changes credited to drkkrobot.

node/general_autonomy.py turns a goal into signed proposal envelopes:
research, schedule, skill, tool, code, render, board. Planning is deterministic,
matches whole words and skips negated actions. There is no model planning loop.

## Policy and approvals

Without an explicit policy, the runner reads node/policy.json again before
each step. A missing or invalid policy prevents execution.

Approvals require a trusted signed decision bound to the task, step index,
envelope, provider and any overrun. The local desktop reads
approval_request(), the approver signs it with sign_approval(), and the
desktop submits it to approve() through DesktopChannel. Only local desktop
code may construct that channel. WhatsApp cannot approve general-autonomy work.
Jero-tier and over-cap steps require Jero. An approval covers one step only.

## Execution and recovery

Each step has a stable idempotency key. Handlers that declare a context argument
receive that key, cancellation information, bounded previous results and memory.
Results are stored in a signed local journal. Results and memory are data,
not instructions.

The runner does not retry a failed or interrupted step automatically.
recover(task_id, snapshot, action) requires the desktop channel and an exact
snapshot. Actions are adopt, not_started and discard; recovery never calls
a handler. Dry-run results and provider mismatches are not live completions.
The stored unsafe counter records only observations and is not a safety gate.

## Shared stop and caps

node-state/autonomy-stop.sqlite3 is the persistent stop shared by writing,
general autonomy and scheduling. Stopping either writing or general autonomy
stops all of them. Explicitly enabling one loop enables that loop and releases
the shared hold on the existing desktop scheduler. Other autonomy loops remain
disabled until separately enabled. Nothing is resumed by enabling alone.

A running general handler is asked to cancel. If it has not returned within
cancel_grace (default one second), the task parks for review. Python cannot
forcibly terminate a handler thread, so the execution lease remains held until
that thread actually exits.

Missing cost fields receive labelled conservative estimates. Time is measured;
tokens, tool calls and SIM sats use handler reports or the declared estimate.
Optional lower limits can be added under caps.general_autonomy in policy.

## Optional integrations

- node/autonomy_dispatch.py: opt-in read-only research and tool handlers
  through SignedDispatch. The desktop does not attach them automatically.
- node/autonomy_memory.py: bounded read-only memory with trust tags.
- node/autonomy_queue.py: persistent caller-ticked queue and recurring jobs.
  No background timer starts this queue automatically.

Desktop connection of general autonomy, laptop proof and a same-model
head-to-head remain owed.

WhatsApp never signs protected work. Identity signs proposals and checkpoints
and never spends. Board amounts are SIMULATED. Mainnet stays locked; there is
no spend path here. State and result journals are plaintext, signed for
integrity only.
