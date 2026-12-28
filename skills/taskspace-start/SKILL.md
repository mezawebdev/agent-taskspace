---
name: taskspace-start
description: Start work here or open a requested interactive agent in a visible terminal pane.
disable-model-invocation: true
---

Use the `taskspace` skill. The equivalent of `taskspace start` for an open chat is `join`.
Reuse this conversation unless the user asked for a new session or different harness.
In that case use `taskspace-dispatch`, including `--from ID` for continuing inactive work.
Never block a shell tool with a nested interactive agent.
