# Local memory and autonomy review

Source review of Mya 49a3cbf and Hermes 95e707d. No live comparison.

1. **Recent context.** [Hermes memory limits](https://github.com/NousResearch/hermes-agent/blob/95e707d1a2d73f8624480957e192a7bdb4cb6e5b/tools/memory_tool.py#L56) and [session search](https://github.com/NousResearch/hermes-agent/blob/95e707d1a2d73f8624480957e192a7bdb4cb6e5b/tools/session_search_tool.py) separate bounded notes from FTS5 recall. In app.memory_search the snapshot used the start of concatenated files. A long MEMORY.md hid every recent update. A promotion file also consumed a daily slot. This PR caps reads, reserves fresh context for two dated logs and uses their newest entries. Search indexing still reads entire documents. The snapshot is available through the desktop search API. node/harness.load_wake_files records file hashes and sizes. Automatic injection into model prompts remains outside this change.
2. **Scheduling.** [Hermes cron](https://github.com/NousResearch/hermes-agent/blob/95e707d1a2d73f8624480957e192a7bdb4cb6e5b/cron/scheduler.py) runs due tasks through the gateway. Mya's node/loop.PersistentLoop.tick calls node/scheduler.py and stages proposals. node/planner.py handles plans. A scheduled proposal alone gives no evidence of autonomous completion.
3. **Delegation.** [Hermes delegation](https://github.com/NousResearch/hermes-agent/blob/95e707d1a2d73f8624480957e192a7bdb4cb6e5b/tools/delegate_task_tool.py) has a model-facing child task tool. Mya has node/worker.py guest plans and signed jobs. Independent model workers with supervised fan-out and joined results remain unproven.
4. **Skills.** [Hermes skill editor](https://github.com/NousResearch/hermes-agent/blob/95e707d1a2d73f8624480957e192a7bdb4cb6e5b/tools/skill_manager_tool.py) supports direct creation and editing. Mya's node/skills.py provides creation, refinement, trials, rollback and a local hub queue. Keep review gates in place. No new skill execution privileges.

The actual app.start launcher calls node/models.launch_args. The 9B full
GPU profile requests 8,192 tokens, hybrid requests 32,768, and 4B and CPU
paths request 4,096. These settings include space needed for output and
tool context. The snapshot limit of 2,200 characters gives no fixed token
count. Verify tokenization, headroom and throughput on the laptop before
expanding context. No RTX residency measurement was made.
