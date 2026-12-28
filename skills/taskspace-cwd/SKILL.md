---
name: taskspace-cwd
description: Use when the user asks which checkout the current Taskspace chat is working in.
---

Run `taskspace cwd` with the current chat's command prefix. Use the returned path as
the working directory for shell tools and as the base for absolute file paths.
Verify with `pwd`. If unbound or detached, resolve the assignment with the main
`taskspace` skill before editing. Never use a peer's session ID.
