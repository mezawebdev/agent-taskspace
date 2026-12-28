---
name: taskspace-resume
description: Continue Taskspace work from a previous agent or unblock the current assignment.
disable-model-invocation: true
---

Use the `taskspace` skill. Find the requested work by topic with `tasks` and `show ID`.
Recover an inactive assignment here with `taskspace -w NAME join --agent HARNESS --from ID`.
Check the handoff and Git state in the returned checkout. `taskspace resume` is only for
clearing a resolved blocker on your live assignment. Continue the requested work.
