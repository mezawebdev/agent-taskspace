---
name: taskspace-checkpoint
description: Save work so far, verification and any known next step in Taskspace.
---

Run commands yourself. Check `taskspace status` for this chat's assignment and checkout.
If outside a workspace, use the `taskspace` skill to resolve it. Use `-w NAME` before
the command when unbound. An unbound checkpoint is workspace-wide; never assume ownership
of someone else's assignment. Use the explicit command prefix from join if provided.

Check `git status --short` in the actual checkout when in Git. Summarize what changed, what you
verified and any remaining uncertainty. Mention relevant relative paths and test commands.
Use `taskspace checkpoint "summary"` or `taskspace checkpoint --file -` with a literal quoted
heredoc. Add `--next "specific action"` only for a known next step. A progress report can
stand on its own. Include failed approaches when that would save repeated work.
Never include passwords, environment dumps, unredacted logs or entire conversations.
Use `taskspace note` for cross-session discoveries. Let the user decide when to close the workspace.
Confirm the saved checkpoint. For a handoff to another session now, run `taskspace leave`
after saving in a joined chat. For a routine checkpoint keep the current assignment.
