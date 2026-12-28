<p align="center">
  <img src="docs/assets/taskspace.svg" width="100" height="100" alt="">
</p>
<h1 align="center">Taskspace</h1>
<p align="center">Persistent workspaces and shared context for coding agents.</p>

Start in Codex. Continue in Claude Code. Pick up where you left off in OpenCode.
Taskspace keeps the checkout, decisions, and progress together on your machine.

## Install from chat

On macOS or Linux, you’ll need Git and Python 3.12 or newer (`python3` on your PATH).
Paste this into Codex CLI, Claude Code, or OpenCode from any directory.

```text
Install Taskspace from https://github.com/mezawebdev/agent-taskspace.git
Follow AGENTS.md in that repository. Preview the changes, then install
and verify the CLI, skills, and supported hooks.
```

Already in a clone? Just say **“Install Taskspace from this checkout.”**

Keep the clone in place. The installer links `~/.local/bin/taskspace` and three
skills in each agent’s skills folder. It also sets up hooks for Codex and Claude Code.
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

## Privacy and removal

Taskspace saves notes, decisions, and checkpoints under `~/Workspaces` by default.
It doesn’t copy chat transcripts. Your agents can share saved context with their
model providers, so leave secrets out of task descriptions and notes.

Ask **“Disable Taskspace hooks”** to keep the skills, or **“Uninstall Taskspace”**
to remove the hooks and links. Both keep your workspaces, code, and history.
[Privacy and security details](SECURITY.md)

## Updates

Ask **“Is Taskspace up to date?”** to check, or **“Upgrade Taskspace”** to
install the latest stable release. Updates only run when you ask.

Still on 0.2.0? Ask your agent to follow the
[one-time upgrade instructions](AGENTS.md#upgrading-from-020).

[Releases](https://github.com/mezawebdev/agent-taskspace/releases) · [Reference guide](docs/guide.md) · [Agent instructions](AGENTS.md) · [MIT license](LICENSE)
