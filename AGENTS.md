# Taskspace instructions for coding agents

## When the user asks to install Taskspace

Handle the entire installation in the current chat. This includes requests like
“Install Taskspace from [github_url]”, “taskspace install” and “/taskspace install”.
Do not create a workspace, start another agent, or ask the user to run shell commands.

1. **Locate the source.** For a local install, use the Taskspace clone the user opened.
   For a URL, use a persistent checkout outside the
   user's current project, normally `~/.local/share/agent-taskspace`. Create the parent
   directory and use `git clone -- "$url" "$dest"` with the supplied URL. If the
   destination exists, verify the Git remote and reuse the matching checkout. Never
   overwrite, reset or pull over an existing checkout. Ask before resolving a conflict.
2. **Check prerequisites.** Work from the clone root for the remaining steps. Check
   `python3.15 --version` and `git --version`. Inspect the launcher and
   `taskspace/install.py` and `integrations/hook.py` before running `./bin/taskspace doctor`.
   Follow the host's normal trust and permission checks. If Python 3.15 is missing,
   report the dependency and use an approved installation method if available.
3. **Preview.** Run `./bin/taskspace install --dry-run`. By default the installer targets
   detected harnesses. If the user specified particular harnesses, or the current host
   is missing from detection, pass `--agent codex`, `--agent claude`, `--agent opencode`
   or `--agent opencode-v2` as appropriate. Repeat the flag for multiple hosts and use
   the same selection for every step. Check that the intended directories appear.
   Codex uses `~/.agents/skills`, Claude Code uses `~/.claude/skills` and OpenCode uses
   `~/.config/opencode/skills`. If multiple paths point to the same directory the
   installer prints that resolved directory once.
   The preview lists the Codex and Claude hook files to merge. Use `--no-hooks` for
   links only if requested. Keep the same flags for the preview, install and recheck.
4. **Install.** Run `./bin/taskspace install` with the selected flags. This symlinks
   `~/.local/bin/taskspace` and three skills from the checkout — `taskspace`,
   `taskspace-checkpoint` and `taskspace-dispatch`. On upgrade, review the preview for
   retired command shortcuts linked to this checkout. Leave unrelated links alone.
   It merges Taskspace hooks into Codex's `hooks.json` and Claude Code's `settings.json`.
   Keep other settings, hooks and skills intact. Never change shell profiles, global
   instructions, trust settings or permissions. If a conflict or denied write blocks setup,
   identify the exact path and what remains uninstalled. Report only verified changes.
5. **Verify.** Run `~/.local/bin/taskspace --version` and repeat the preview. It must
   report zero new links, no retired shortcuts and no pending hook merges. Check that `command -v taskspace`
   resolves to this installation.
   If PATH misses or shadows it, use the absolute path and mention that in the report.
   Summarize the checkout to keep, installed skills directories and verification.
   If installing Codex hooks, tell the user to review them once in `/hooks`. Only they
   can trust new or changed hooks. Distinguish configuration from confirmed execution.
   Explain that fresh chats can pick up the skills and the user can just describe a task.

Return to the original project after installing from a URL. The clone must stay in place
because the links point to it. Never install from a temporary checkout.

## Working in this repository

During setup, keep the current directory in this checkout. For other coding requests with
Taskspace installed, follow `skills/taskspace/SKILL.md`. Run the offline tests with
`python3.15 -m unittest discover -s tests -v`. Keep the runtime standard-library only.
