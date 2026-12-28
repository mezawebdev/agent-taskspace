---
name: taskspace-watch
description: Follow live Taskspace activity for a requested time or until a milestone.
disable-model-invocation: true
---

Use `taskspace status` and recent `updates --peek` to locate the workspace and cursor.
Run `taskspace watch --after N` (put `-w NAME` before `watch` for a named space) with a
bounded tool timeout or stoppable background job. Stop it at the agreed milestone or
time. Report relevant events and whether monitoring is still active.
