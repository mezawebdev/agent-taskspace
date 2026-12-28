---
name: taskspace-probe
description: Test a real Taskspace pane or tab in Herdr or cmux without invoking a model.
disable-model-invocation: true
---

For an explicit terminal test, check `taskspace doctor`, resolve the workspace with the
`taskspace` skill, then run `taskspace probe` with the requested `--terminal herdr|cmux`
and `--layout right|down|tab`. Report the pane ID and connection result. The shell stays
open. Check status before retrying a failed launch.
