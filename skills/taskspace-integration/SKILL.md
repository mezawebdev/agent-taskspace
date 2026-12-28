---
name: taskspace-integration
description: Inspect or set up optional Taskspace hooks for Claude Code, OpenCode V2 or Codex.
disable-model-invocation: true
---

Run `taskspace integration claude`, `taskspace integration opencode-v2` or
`taskspace integration codex` for the selected harness. This prints configuration.
Only merge settings when requested, preserving other entries and normal trust prompts.
Codex and Claude Code use native session IDs in joined chats and also support launched
workers. For a requested install use the installation section in the source `AGENTS.md`.
Codex users review new hooks in `/hooks`. OpenCode V2's plugin is for launched sessions.
Use `taskspace updates` when hooks are unavailable.
