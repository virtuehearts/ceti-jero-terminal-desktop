# Repository hygiene · 2027-01-02

Read-only snapshot before Round 3. GitHub returned 50 PRs through #63 and git ls-remote returned 56 branches including main. The table compares each remote tip with the full parent history of main at e4b22a0. Reachability alone does not establish that a branch is safe to delete. Jero decides.

## Open PRs with heads already in main

GitHub still reports these eight PRs open against astra/thinking-loop. Each listed merge commit is reachable from main and has the exact PR tip as its second parent. Review the obsolete target before closing. No further merge into main is indicated by this snapshot.

| PR | Head branch | Tip | Merge in main |
| --- | --- | --- | --- |
| [#43](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/43) | astra/memory-provenance | 6df19fe | [349cb29](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/349cb293455a9c51ac8493dfd7b3616a024438e1) |
| [#44](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/44) | astra/mya-personality | 25e780b | [9e273a2](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/9e273a2607bcdcdb4b9c975e43a16f9c3a2773bf) |
| [#45](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/45) | astra/planning-depth | a2f7f30 | [df00ceb](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/df00cebb8999c691d494b086eb7d9f442bf765f0) |
| [#46](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/46) | astra/home-controls | a7dc1c3 | [bca01dc](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/bca01dcc18563c75d1b5d7a4ea80d18c34685c3a) |
| [#47](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/47) | astra/windows-proof | 7bb4b6a | [5c11863](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/5c11863ddfc5ae5e9b7acee20415d2a0624d4680) |
| [#48](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/48) | astra/voice-budget | a14b3a3 | [2ffdb80](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/2ffdb800d1ec641b6550f885e1c23787a482d549) |
| [#49](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/49) | astra/skill-trials | 092fd68 | [a4ffc75](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/a4ffc7525310b7b3483f66b89c3bb7fd431d0a3e) |
| [#50](https://github.com/virtuehearts/ceti-jero-terminal-desktop/pull/50) | astra/initiative | 007ef49 | [dba708a](https://github.com/virtuehearts/ceti-jero-terminal-desktop/commit/dba708ad80f94845c9b732709ba28e449cf4ed7b) |

## Other retained branches

Tip in main means the exact commit is reachable. Unconfirmed means keep for review, including possible squash or cherry-pick history.

| Branch | Tip | In main | PR at this tip |
| --- | --- | --- | --- |
| astra/animated-hud-production | 55e1bac | yes | #54 merged |
| astra/autonomy-checkpoints | e6e62df | yes | #36 merged |
| astra/benchmark-evidence-0111 | 13f5dd2 | yes | #21 merged |
| astra/bounded-daily-memory | 97a39ba | yes | #24 merged |
| astra/chat-harness-polish | a3e76a8 | yes | #53 merged |
| astra/clip-presence-093 | 10d569a | yes | #18 merged |
| astra/desktop-ci-motion-proof | 8b189de | yes | #35 merged |
| astra/destination-context-093 | 5f00b0c | yes | #19 merged |
| astra/honesty-fixes | 4f3ec89 | yes | #51 merged |
| astra/hud-sprites-01133 | 52cb0fe | yes | #29 merged |
| astra/installer-091 | 4f36fc2 | unconfirmed | #14 closed |
| astra/jt98-presence-accessibility | c27babe | yes | #17 merged |
| astra/laptop-operator-evidence | adb8f1e | yes | #26 merged |
| astra/laptop-proof-harness | 7d55d98 | yes | #52 merged |
| astra/laptop-trials | 73b7c3e | yes | #22 merged |
| astra/live-local-planner | 24e75d5 | yes | #40 merged |
| astra/local-chat-brain | 760acea | yes | #41 merged |
| astra/maxuse-a | e4a0fec | yes | #55 merged |
| astra/maxuse-b | 7cc0bae | yes | #56 merged |
| astra/maxuse-c | 49317df | yes | #58 merged |
| astra/maxuse-d | f05e217 | yes | #59 merged |
| astra/maxuse-e | 2eb4d25 | yes | #57 merged |
| astra/morning-ui-controls | 06b8176 | yes | #27 merged |
| astra/mya-motion | 095786a | yes | #33 merged |
| astra/node-b-marketplace | b12ac46 | yes | #32 merged |
| astra/polish-round-2 | 55ada9f | yes | #63 merged |
| astra/qemu-research-boundaries | 137741e | yes | #31 merged |
| astra/queue-crash-recovery | 1b3fd68 | yes | #20 merged |
| astra/regression-091 | 66b49c1 | yes | #16 merged |
| astra/review-followup | 21513de | yes | #62 merged |
| astra/speech-091 | 51a3d47 | unconfirmed | #15 closed |
| astra/sysop-harness-motion | a349cd6 | yes | #34 merged |
| astra/testday-companion | 6e7caf1 | yes | #60 merged |
| astra/thinking-loop | ab0b894 | yes | #42 merged |
| astra/trial-evidence-eligibility | 81fe053 | yes | #30 merged |
| astra/trial-recovery-evidence-01133 | 3d83547 | yes | #28 merged |
| astra/vault-egress | 2ccb9c2 | yes | #23 merged |
| astra/windows-repair-injection | 43977ac | yes | #25 merged |
| astra/zero-failure | 2a0731b | yes | #61 merged |
| autonomy-general | 4b195ae | yes | #37 merged |
| autonomy-initiate-home | 7ce5c80 | yes | #38 merged |
| fix/autonomy-repeated-work | 962e0e6 | yes | #39 merged |
| genesis/parity-self-test | 4560356 | yes | — |
| grok8-mya-here | 6651e87 | yes | — |
| neon-readme-01131 | 2d57ad3 | yes | — |
| neon/autonomy-brain | 29f2aa8 | yes | — |
| ui-polish-astra4 | 7f6a375 | yes | — |
