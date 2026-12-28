<p align="center">
  <img src="docs/assets/taskspace.svg" width="100" height="100" alt="">
</p>
<h1 align="center">Taskspace</h1>
<p align="center">Start a task in Codex, get a review in Claude Code, and pick it up tomorrow in OpenCode.</p>

Taskspace keeps the checkout, decisions, and progress for each task in a local workspace.
Agents share notes and checkpoints across sessions. Taskspace stores them locally
without copying your chat transcripts.

## Install from chat

On macOS or Linux, you’ll need Git, `python3.15` on your PATH, and access to this
repository. Paste this into Codex CLI, Claude Code, or OpenCode from any directory.

```text
Install Taskspace from https://github.com/mezawebdev/agent-taskspace.git
Follow AGENTS.md in that repository. Preview the changes, then install
and verify the CLI, skills, and supported hooks.
```

Already in a clone? Just say **“Install Taskspace from this checkout.”**

Keep the clone in place. The installer links three skills and a command-line tool
that the agent runs for you. It also sets up hooks for Codex and Claude Code.
**In Codex, review the hooks once in `/hooks`.**

## Usage

Open your coding agent in the project and ask for a change as usual.

> **You** — Add a dark mode toggle to the settings page.

The agent checks for related work. For a new task, it creates a workspace and
uses a separate Git worktree when the repo is clean. Your chat stays open.

> **You** — Save what you’ve done so far. I’ll pick this up tomorrow.
>
> **Agent** — I added the toggle and verified that it switches themes. The setting
> still resets on reload. I saved that as the next step.

The next day, open the project in any supported agent on the same machine.

> **You** — Continue the dark mode task.
>
> **Agent** — I found the checkout with the toggle. I’ll make the theme persist
> across reloads and add a test for it.

The new session gets the saved progress and the same files. You don’t need to
paste the old conversation or look up a session ID.

## Updates

Ask **“Is Taskspace up to date?”** to check, or **“Upgrade Taskspace”** to
install the latest stable release. Updates only run when you ask.

Still on 0.2.0? Ask your agent to follow the
[one-time upgrade instructions](AGENTS.md#upgrading-from-020).

[Releases](https://github.com/mezawebdev/agent-taskspace/releases) · [Reference guide](docs/guide.md) · [Agent instructions](AGENTS.md)
