# Taskspace guide

[Install from chat](../README.md#install-from-chat) · [Task memory](#task-memory) · [Agent updates](#cross-agent-updates) · [Dispatch](#interactive-dispatch)

## Version checks and upgrades

`taskspace --version` prints the local version offline. `taskspace version` also
queries the official Git remote for stable `vMAJOR.MINOR.PATCH` tags. Both
annotated and lightweight tags work. Prereleases are skipped. There is no timer,
background update check, or update during installation or session start.

`taskspace upgrade --dry-run` checks the source checkout and previews the
existing installation. `taskspace upgrade` fetches the release, checks that it
belongs to main and can be fast-forwarded, then runs the new installer with
`--refresh`. The installer finds existing skill links and hooks, including
skills-only installs, without adding newly detected agents. The preview uses
the current installer. A second preview runs from the new version before it
changes links or configuration. See [agent instructions](../AGENTS.md#upgrades)
for verification and recovery.

## Removal

The agent first resolves `~/.local/bin/taskspace` and runs these commands from
the source clone. Use `--hooks-only` on all three calls to disable hooks and
keep the skills and CLI.

```sh
./bin/taskspace uninstall --dry-run
./bin/taskspace uninstall
./bin/taskspace uninstall --dry-run
```

The last preview should report zero links and zero hook files. Removal checks
links under `~/.agents/skills`, `~/.claude/skills`, and `~/.config/opencode/skills`,
including shared directories. It removes only matching Taskspace commands from
Codex's `hooks.json` and Claude Code's `settings.json`. Use the same `CODEX_HOME`
and `CLAUDE_CONFIG_DIR` overrides used at install time. Symlinked settings are
edited at their targets. Empty JSON files may remain as `{}`.

The clone, workspaces, checkouts, and any separately configured OpenCode plugin
stay in place. Keep the clone until you have removed any manual references.
Use a normal install to enable hooks again. A refresh preserves opt-outs.

## Terminal examples

The agent runs these commands. These examples use actual CLI output from
simulated sessions with a custom terminal theme.

**Shared workspace** — Codex and Claude Code are working on the same checkout.

![Two agents working on a checkout issue](assets/status.png)

**Resuming work** — OpenCode can see the checkpoint and next test for the
same assignment.

![OpenCode resuming the retry fix](assets/handoff.png)

## Command reference

The main `taskspace` skill handles everyday requests. `taskspace-dispatch` handles
delegation and `taskspace-checkpoint` saves handoffs. If you installed individual
command shortcuts, rerun the installer. The preview lists retired links, and the
installer removes only shortcuts pointing to this checkout. For example, use
`/taskspace resume checkout` in Claude Code to pick up a task.

Use Python 3.12 or newer (`python3` on PATH) on macOS or Linux. The core uses only the standard library.
Install Git, harnesses and terminal tools separately on the host where the code lives.

```sh
# From this project directory, in each shell:
export PATH="$PWD/bin:$PATH"
taskspace doctor
taskspace demo     # temporary workspace, no model or terminal required
```

### Join an open chat

For a new task in the current project, the agent can create a workspace and join it
in one step with `taskspace join --new checkout --agent claude 'Fix payment retries'`.
The workspace holds task memory under `~/Workspaces`. A clean Git repository gets a
new checkout under `~/Worktrees`. With local changes, no initial commit, an existing
linked worktree or a non-Git directory, the agent works in place. Use `--cwd PATH`
to select an existing directory explicitly.

`taskspace cwd` prints the bound checkout. The agent sets its working directory for
each tool call and verifies it with `pwd`. The CLI cannot change a parent process's
directory. For explicit workspace creation and recovery, use the following sequence.

```sh
taskspace create checkout --repo ~/Projects/backend --goal 'Fix payment retries'
taskspace -w checkout join --agent claude 'Fix declined-card retries'
taskspace updates
taskspace checkpoint 'Refresh implemented.' --next 'Test a second decline'
taskspace leave
# From the next chat, find the assignment by topic and continue it:
taskspace -w checkout tasks
taskspace -w checkout join --agent opencode-v2 --from ID
```

`join` registers the current agent, returns its checkout and brief, and runs no other
process to supervise it. Target the returned checkout explicitly for edits and commands.
To keep existing local edits, create a space without `--repo` and `join --cwd PATH`.
`leave` releases ownership immediately and preserves the handoff. For an
interactive handoff to a new pane use `dispatch --agent codex --from ID` after release.

Each chat has its own local pointer under `$TASKSPACE_HOME/.sessions/` (default
`~/Workspaces/.sessions/`) keyed by a digest of `CLAUDE_CODE_SESSION_ID`,
`OPENCODE_SESSION_ID` or `CODEX_THREAD_ID`. The workspace database owns all task data.
When no single native ID is available, repeat the command prefix printed by `join`.
Explicit `-w` can inspect a different space without changing this chat's binding.
Joined chats pull `updates` at task boundaries. Workspace calls refresh their activity;
after 90 seconds of inactivity they can be resumed elsewhere. A replaced chat cannot
reclaim ownership by publishing late. Use `leave` to detach it.

### Launch a new interactive process

```sh
taskspace create checkout --repo ~/Projects/backend --repo ~/Projects/frontend \
  --goal 'Keep payment selection after a declined card'
cd ~/Workspaces/checkout
taskspace start claude --repo backend 'Implement retry handling'
```

In another terminal, independently:

```sh
taskspace -w checkout start opencode-v2 --repo frontend 'Trace selection reset, read only'
```

The assignment is optional. `taskspace start codex` opens a fresh session with the current
brief. Use `--repo NAME` to select among multiple repositories, `--cwd PATH` for a specific
directory, or launch from inside a checkout. The original `--agent NAME` syntax also works.

## Task memory

```text
~/Workspaces/checkout/
├── context/
│   ├── TASK.md                 goal, assignments, latest checkpoints and blockers
│   ├── DECISIONS.md            active choices and unresolved conflicts
│   └── BRIEF.md                bounded bootstrap for a fresh session
├── repositories/
│   ├── backend/worktrees/main/
│   └── frontend/worktrees/main/
└── state/
    └── state.sqlite3           source of truth, including full history
```

**Use the CLI to update memory.** Markdown files are regenerated, not hand-edited.
Store what would be costly to reconstruct: intent, constraints, rationale, failed approaches,
non-obvious findings and next actions. Point to code for facts the repository already explains.

```sh
taskspace goal 'Retain selection after declines; never retry a captured payment'
taskspace note 'The provider invalidates the token on a decline.'
taskspace decision --topic retry 'Request a new token because the old one cannot be reused.'
taskspace checkpoint 'Implemented token refresh; unit tests pass.' --next 'Test a second decline'
taskspace blocked 'Need a sandbox card'
taskspace resume                     # unblock a live assignment
taskspace checkpoint 'Regression test passes in tests/test_retry.py'
```

- **Notes** are append-only discoveries. **Checkpoints** describe work so far. Each assignment's
  latest checkpoint follows it across sessions. Add `--next` when you know the next action.
  Earlier checkpoints remain in `taskspace log`.
- **Decisions** remain current until explicitly superseded. Two active decisions on one
  `--topic` are flagged for review. Use `taskspace decisions` to see IDs, then e.g.
  `taskspace decision --topic retry --supersedes 12 --supersedes 14 'Agreed choice and rationale'`.
  A concurrent attempt to replace a retired decision fails instead of overwriting it.
- In an unbound shell, notes, decisions and checkpoints are workspace-wide. Pass `--session ID`
  to target a session. `blocked` and `resume` require a live session.
- SQLite WAL serializes local writes. Each generated file is replaced atomically under a
  write reservation. If rendering fails, the committed event stays saved. Run `taskspace brief`
  to rebuild. Keep the live database on one machine, not a network-synced folder.

## Next-day recovery

```sh
taskspace -w checkout tasks          # assignment IDs, owners, checkouts and handoffs
taskspace -w checkout show ID        # full assignment and latest handoff
taskspace -w checkout start codex --from ID
```

`--from` reuses an assignment and its checkout with a new session ID. It refuses
to take over a live assignment. A blocked assignment stays blocked until `taskspace resume`.
Closing a session leaves the assignment available. Earlier versions' completion reports
appear as checkpoints and those assignments can be resumed.

`taskspace status` shows live and recent sessions. The worker samples Git HEAD, branch
and filenames roughly every 20 seconds and at exit. A missing heartbeat becomes stale after
90 seconds. Recheck Git when resuming; reasoning not yet published cannot be recovered.

`taskspace brief` refreshes the generated view. Sections have separate budgets so activity
cannot displace decisions and handoffs. `[…]` marks abbreviated text. Use `taskspace log --id N`
for a full event, `taskspace log --after N` for history and `taskspace watch` for a live feed.

## Cross-agent updates

Publishing is immediate. Delivery occurs at the next supported harness boundary or when
an agent runs `taskspace updates`. Idle agents aren't woken. Peer pages are oldest-first;
long messages continue across pages. The cursor advances after successful CLI output, not
when the model has understood it. Interrupted or simultaneous reads may repeat a page.
`taskspace updates --peek` leaves the cursor alone. In a normal shell `updates` shows recent
events without affecting any agent. Git sampling and probes stay out of agent update pages.

### What happens in a normal chat

The [Codex CLI](https://developers.openai.com/codex/hooks/) and
[Claude Code](https://code.claude.com/docs/en/hooks) integrations use three command hooks.

| When | What the agent receives |
| --- | --- |
| Session starts, resumes or compacts | A short reminder to use the Taskspace skill for coding work, or the current assignment, checkout and brief if already joined. |
| You submit a prompt | The joined chat's checkout and unread peer updates. |
| Tools return | New updates after each Codex tool or each Claude Code tool batch. |

Hooks match the native session ID to the chat binding and refresh its activity. Opening a
chat creates no workspace. The agent chooses a workspace and uses its checkout for tools.
Prompts and tool results can arrive in the hook input. Taskspace uses only routing metadata,
never saves those payloads and never reads transcripts. Checkpoints remain explicit.

The installer merges events into `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`)
and `$CLAUDE_CONFIG_DIR/settings.json` (default `~/.claude/settings.json`). It preserves
other hooks and skips matching commands on reinstall. Use `install --no-hooks` for links
only. This leaves any previously installed hooks in place.

For shared dotfiles, keep generated skill links local and rerun the installer on
each machine. Hook commands use `python3` from PATH and `$HOME/.local/bin/taskspace`.
The Claude hooks stay idle until both the CLI and main skill are installed.

### Interactive launches

| Harness | Integration |
| --- | --- |
| `claude` | Session-scoped hooks on prompt submission, after a tool batch, and on compaction/resume/clear. |
| `opencode-v2` | Standalone server and bound session ID. Optional plugin adds new updates to outgoing model requests. |
| `codex` | The same trusted hooks, scoped to the launched worker. |
| `opencode` | Basic interactive `--prompt` launcher, with explicit `taskspace updates`. |

For manual configuration or inspection, these commands print JSON without writing settings.

```sh
taskspace integration opencode-v2    # plugins array in ~/.config/opencode/opencode.json(c)
taskspace integration codex          # hooks in ~/.codex/hooks.json; review with /hooks in Codex
taskspace integration claude         # hooks in ~/.claude/settings.json
```

Use `TASKSPACE_OPENCODE_V2=opencode` if your V2 executable is named `opencode`.
The plugin requires [OpenCode V2](https://opencode.ai/docs/build/plugins/server/).
[Codex](https://developers.openai.com/codex/hooks/) requires trust for new or changed hooks.
If hooks are unavailable, the shared rules instruct agents to pull updates.

All launches include `rules.md`, the brief and the assignment. The worker sets `TASKSPACE_ROOT`,
`TASKSPACE_SESSION`, `TASKSPACE_SKILLS`, `TASKSPACE_CLI`, `AGENT_NAME` and PATH. Checkpoints
depend on agents or humans making explicit CLI calls. No transcripts are ingested. Don't put
secrets in task text: the initial prompt is a process argument and is sent to the selected model.
Normal harness permissions apply, including for access to state outside a worktree.

## Interactive dispatch

```sh
taskspace dispatch codex --repo backend --worktree --name tests 'Write retry tests'
taskspace dispatch claude --repo frontend --layout tab 'Review the current diff'
taskspace status
taskspace repos
```

Ask an agent to use `taskspace-dispatch` for a quick research pass and enriched assignment.
Plain `dispatch` forwards your text. `taskspace-checkpoint` describes a concise handoff.
Dispatch returns a session and pane ID. A launch request doesn't prove the model is ready.

- Terminals: `--terminal cmux|herdr`, `--layout right|down|tab`. Caller context is detected
  automatically. On a remote host, run the terminal server, CLI and harness there together.
- Assignments: `--file PATH`, `--file -`, or `dispatch --batch DIR` for `.md` and `.txt` files.
  `--dry-run` previews launches. `--wait --timeout 300` waits for each new worker to
  publish a checkpoint, report a blocker or exit. A checkpoint counts as a successful
  report and the worker can keep going. A blocker, failure, timeout or exit without a
  checkpoint returns a nonzero status.
- A new worktree starts at committed HEAD on a fresh branch. Pending edits stay behind.
  Without `--worktree`, agents share the selected checkout. Read-only wording is a request,
  not isolation. Use Git to merge or remove worktrees; retain the original repositories.
- `taskspace init` initializes the current directory. `taskspace list` lists named spaces.
  Set `TASKSPACE_HOME` (default `~/Workspaces`), `TASKSPACE_AGENT` or `TASKSPACE_TERMINAL`
  for defaults. `-w NAME` or `--root PATH` selects a workspace from anywhere.

**v0.1:** Close old workers first. Opening an existing `.ats/state.sqlite3` upgrades it
transactionally in place, importing `CONTEXT.md` as the initial goal. Legacy workspaces
retain `.ats/` for generated files and the original checkout paths. Use `taskspace goal`
for subsequent edits. The old `ATS_HOME`, `ATS_AGENT` and `ATS_TERMINAL` defaults still work.

## Development

### Publishing a release

Use stable semantic versions. Update `__version__` in `taskspace/__init__.py`
and run the test suite. Once the release commit is on main and CI passes, publish
a GitHub release targeting that exact commit with a matching `vMAJOR.MINOR.PATCH`
tag. Stable tags are immediately discoverable by installed clients. Never move
a published tag. Verify the version and upgrade preview from a fresh clone.

Keep the source tree together. The launcher in `bin/taskspace` loads the Python package
from this checkout, and workers resolve `rules.md`, `skills/` and `integrations/` relative
to it. Commit those files alongside tests. Install terminal
executables separately. Keep local workspaces, generated context, databases, session
bindings and environment files out of Git.

### Verification

The GitHub Actions workflow runs the offline suite on Linux and macOS with Python
3.12 through 3.15. To run it from the repository root, use the first command below.

```sh
python3 -m unittest discover -s tests -v
# Optional: exercise the real OpenCode V2 plugin against a local fake model
TASKSPACE_TEST_OPENCODE=opencode-v2 python3 -m unittest discover -s tests -p test_opencode.py -v
```

The standard suite uses temporary Git repositories, concurrent writes and simulated harnesses
and terminals. For a real terminal smoke test inside a workspace, run `taskspace probe` and
`taskspace probe --layout tab`. Both leave a shell open and invoke no model.
