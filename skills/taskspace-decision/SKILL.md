---
name: taskspace-decision
description: Record a Taskspace decision and rationale or supersede a previously agreed choice.
disable-model-invocation: true
---

Use the `taskspace` skill to resolve scope. Run `taskspace decisions` first. Save the
settled choice and reason with `taskspace decision --topic SLUG --file -` and a quoted
heredoc. For an agreed replacement add `--supersedes N` per old event. Surface unresolved
conflicts; if an event has changed, reread decisions instead of blindly retrying.
