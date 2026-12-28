---
name: taskspace-dispatch
description: Start a visible interactive Claude Code, OpenCode or Codex session in Herdr or cmux when the user requests Taskspace delegation, parallel work or another harness.
---

Only dispatch the work explicitly authorized by the user. Run the commands yourself.
For work in the already open chat use the `taskspace` skill and join instead. Never run
an interactive `taskspace start` in a captured shell. For another session check
`taskspace status` and `taskspace brief`; resolve unclear targets via the `taskspace` skill.
Use `taskspace -w NAME …` from outside a workspace, or the command prefix returned by join.
Check `taskspace doctor` for available harnesses and terminal context. Use the requested
`--agent claude|opencode-v2|opencode|codex`, and `--terminal herdr|cmux` if needed.

To continue an existing assignment check `taskspace tasks` and `taskspace show ID`.
For your own joined work checkpoint and leave before transferring it. Use
`taskspace -w NAME dispatch --agent codex --from ID` with the requested harness.
Never take over live work. For an idle session ask it to review the brief and await direction.

For new assignments separate independent requests, preserve each original
request, and briefly inspect relevant files, conventions and tests. Ask about unclear scope.
For each assignment pipe one literal, quoted heredoc to the CLI, replacing the example text.
Use a distinct delimiter that does not occur in the input.

```sh
taskspace dispatch --agent claude --name payment-review --file - <<'TASKSPACE_BRIEF'
Task: Investigate the failure without editing files.
Context: What you already know, including what remains uncertain.
Relevant files: Paths relative to the selected worktree, with a reason for each.
Notes: Constraints, expected result, how to verify it and when to report back.
Original request: Preserve the user's exact wording.
TASKSPACE_BRIEF
```

Use `--repo NAME` or `--cwd PATH` to select a checkout; `--layout right|down|tab`
to place it. For independent code edits use `--worktree` when appropriate.
That creates a branch at committed HEAD, so pending local edits will not transfer. For same-tree
review, specify read-only scope in the brief. Record the returned session ID and pane for the
user. Check `taskspace status` and `taskspace updates` later for progress.
Use `--dry-run` to preview, `--batch DIR` for a requested directory of prepared `.md`/`.txt`
assignments, `--wait --timeout SECONDS` only when asked to wait for a checkpoint, blocker
or worker exit. A checkpoint reports work so far. If dispatch fails,
check status before retrying; never silently substitute a hidden agent.
