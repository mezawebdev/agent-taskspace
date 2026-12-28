---
name: taskspace-log
description: Look up the history or full text of a Taskspace event.
disable-model-invocation: true
---

Run `taskspace log --id N` for one event or `taskspace log --after N` for subsequent
history. Use `-w NAME` before `log` for a named space. Find relevant events by topic
if the user didn't supply a number. Reference event numbers when summarizing evidence.
