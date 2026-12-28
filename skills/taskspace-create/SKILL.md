---
name: taskspace-create
description: Create a named Taskspace for a goal and one or more local repositories, then join this chat.
disable-model-invocation: true
---

Use the `taskspace` skill's create-and-join workflow. Resolve the requested repositories,
derive the goal and short name, and check `taskspace list` for an existing match first.
Run `taskspace create NAME --goal 'objective'` with one `--repo PATH` per requested checkout.
Join here unless asked only to set up. Report the space, actual checkout and next action.
