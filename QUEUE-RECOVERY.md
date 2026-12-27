# Interrupted queue jobs

This change targets one desktop and its local data directory. Stop the old worker before upgrading. Keep the queue database, the jobs folders and node-state together. Run only one desktop per profile. The nonce database is local to that data directory.

## What happens at startup

- The worker reuses the saved signed proposal and any saved VM approval. A VM approval is bound to the local add or retry action. A restart cannot grant another one.
- Before a handler starts, dispatch takes a durable claim on the proposer and nonce. A live executor using the same transport root checks the same database. A preview takes no claim.
- A signed local result can finish the interrupted queue row and repair a missing result entry in the ledger. The next scheduled repeat and the completed row commit together.
- A crash after the claim and before the signed result leaves the job in review. The effect may or may not have happened. A queue database cannot atomically commit a guest action or a remote request.
- Legacy running jobs and unsigned legacy VM jobs need review. A saved VM envelope expires after 24 hours, including time spent scheduled or paused. Expiry prevents new execution. A completed receipt can still be reconciled.

## When a row says review

Pause the queue. Keep the original data directory intact. Check the row number and note, the signed proposal with the matching queue_id, decisions, result, ledger verification and the actual destination. A missing receipt alone cannot establish that work never ran. If the output exists, retain it and avoid a second submission. If an external service is involved, check its own job history. If you establish that nothing happened and still want the work, submit a new job explicitly. Review rows remain visible. There is no automatic retry or manual mark-as-done.

Treat a damaged ledger or a signature mismatch as an integrity problem. Preserve the files and investigate before resuming. Never clear the claims database to force a retry. Ledger verification checks the available chain. It cannot establish that an entire suffix was never removed.

## Reproduce

Run `python -m unittest discover tests -p test_queue_recovery.py -v` in a clean checkout. The tests use a temporary profile and a fixture guest writing one line to disk. Each interruption exits the child immediately. They do not emulate disk power loss or test a real guest.
