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

The installer links `~/.local/bin/taskspace` and three skills to the clone, so keep it in place.
It adds hooks for Codex and Claude Code. **In Codex, review them once in `/hooks`.**
Ask for a skills-only install to skip hook setup.

## Try a handoff

Open a fresh chat in your project and describe the work.

> Keep the selected card after a declined payment. Find out where the selection resets.

The agent looks for a matching workspace or creates one under `~/Workspaces`.
Agents working on the same task can see who’s active and which checkout they’re using.

![Taskspace status showing Claude and Codex working on the checkout issue](docs/assets/status.png)

Before closing the chat, ask **“Save what changed, what you tested, and what’s left.”**
In a new session, try **“Pick up the declined-card fix where we left off.”**

![OpenCode resuming the assignment with its previous checkpoint and next test](docs/assets/handoff.png)

These terminal screenshots use simulated agent sessions. The agents run the commands
for you. Opening extra panes is optional and requires cmux or Herdr.

[Full guide](docs/guide.md) · [Installation instructions for agents](AGENTS.md) · [Development and tests](docs/guide.md#development)
