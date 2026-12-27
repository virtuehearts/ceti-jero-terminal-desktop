---
name: kaggle-launch
description: Launch a private Kaggle kernel inside quota caps
version: 1
triggers: [kaggle, train on kaggle]
permissions: [read, network, queue]
---

Check quota first, private kernel/dataset, signed kaggle_launch job,
watcher reports transitions. Adapter-only downloads.
