---
name: taskspace-blocked
description: Record what is blocking this Taskspace assignment and what would unblock it.
disable-model-invocation: true
---

Use the `taskspace` skill to identify your own live assignment. Checkpoint progress, then
run `taskspace blocked --file -` with a quoted heredoc stating the blocker and specific
input needed. Verify it in `tasks`. Don't change another session's progress.
