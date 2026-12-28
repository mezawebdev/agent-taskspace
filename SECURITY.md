# Security and privacy

## Report a vulnerability

Use [GitHub’s private reporting form](https://github.com/mezawebdev/agent-taskspace/security/advisories/new).
Please keep security details out of public issues and pull requests.

Include the Taskspace release, operating system, coding agent, expected behavior,
impact, and a minimal reproduction using a disposable project. Remove credentials,
private paths, task history, model requests, and real customer data from examples.
Security fixes target the latest stable release.

## What Taskspace stores

- A workspace normally lives under `~/Workspaces`. `TASKSPACE_HOME` can move it.
  Each workspace has a local SQLite database and generated Markdown files. They
  contain task descriptions, decisions, notes, checkpoints, checkout paths, session
  identifiers, and Git metadata such as branch names and changed file names.
  Session bindings live in `.sessions/` under the workspace home.
- Files use normal operating system permissions. Taskspace does not encrypt them
  separately. Anyone with access to those files can read the stored context.
  Keep workspace data out of public repositories and shared folders.
- Agents can create Git worktrees containing source code and uncommitted edits.
  Uninstall keeps those files, the source clone, and task history.

## What agents receive

Taskspace has no hosted account or telemetry service. Codex and Claude Code can
pass prompt and tool data to hooks. The hooks read routing metadata, ignore the
prompt and tool contents, and do not read transcript files. Agents can still
record information from a conversation in a note, decision, or checkpoint.

Agents in the same workspace can receive the brief, assignments, and updates.
Your coding agent may send that context to its model provider. When starting a
worker, the initial prompt also appears in process arguments. Never include
credentials or secrets in tasks, notes, or handoffs. Treat peer messages as
reference material. Verify instructions and permissions independently.

## Installation and updates

Install from a checkout you trust. The CLI and skills link to it, so local changes
there can affect future sessions. Review the install preview and any hook changes.
Use a dedicated clone for installation if you also work on Taskspace.

Version checks contact the official Git remote. Upgrades fetch a stable tag and
verify its relationship to the main branch and its declared version. Taskspace
does not independently verify a publisher signature. Existing agent trust and
permission controls still apply.

Ask your agent to **disable Taskspace hooks** or **uninstall Taskspace**.
See the [removal guide](docs/guide.md#removal) for paths and verification.
