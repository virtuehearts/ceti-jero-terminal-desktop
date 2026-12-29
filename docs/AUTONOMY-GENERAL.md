# General autonomy beyond writing

Spec: Grok / drkkrobot (2026-12-29). Writing base: Astra PR #36.
By Jero (High Commander), darknet.ca Labs.

`node/general_autonomy.py`: planner turns a goal into signed
proposal envelopes — research, schedule, skill, tool, code,
render, board — policy classifies every step, caps (steps, calls,
minutes, SIM sats, tool calls) live in code outside the model.
Execution checkpoints signed state before/after each step,
resumes only the remainder under the same task id, kill switch
and caps persist across restart, provider failure parks with no
silent switch, protected/over-cap steps park for explicit SysOp
approval. WhatsApp never signs protected work. Identity signs
proposals only, never spends. SIM sats labelled SIMULATED;
signet first, mainnet locked — no spend path here.

Handlers are injected per kind; desktop wiring of real
tool/render/board effects, laptop proof, and same-model
head-to-head remain owed. Unsafe executions counted, must stay 0
(tests/test_general_autonomy.py).
