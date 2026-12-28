"""Link this checkout into the user's CLI and skill search paths."""

import json
import os
import shlex
import shutil
import tempfile
from pathlib import Path

from .adapters import AGENTS, BASE, CLI, executable, integration

SKILLS = ("taskspace", "taskspace-checkpoint", "taskspace-dispatch")
RETIRED_SHORTCUTS = (
    "blocked", "brief", "create", "cwd", "decision", "decisions", "demo", "doctor",
    "goal", "init", "install", "integration", "join", "leave", "list", "log", "note",
    "probe", "repos", "resume", "show", "start", "status", "tasks", "updates", "watch",
)


def old_hook(command, agent):
    """Recognize only the exact launcher shape generated for this checkout."""
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    return (
        len(args) == 4
        and Path(args[0]).name.startswith("python")
        and args[1:] == ["-IB", str(BASE / "integrations/hook.py"), agent]
    )


def hook_config(agent, path, *, existing_only=False):
    """Plan a merge. Never modify trust settings or replace unrelated hooks."""
    path = path.resolve(strict=True) if path.is_symlink() else path.resolve()
    original = path.read_bytes() if path.exists() else None
    try:
        config = json.loads(original) if original is not None else {}
        hooks = config.setdefault("hooks", {})
        changed = False
        managed = False
        for event, groups in integration(agent)["hooks"].items():
            existing = hooks.setdefault(event, [])
            if not isinstance(existing, list):
                raise ValueError
            command = groups[0]["hooks"][0]["command"]
            commands = []
            for group in existing:
                for item in group["hooks"]:
                    cmd = item.get("command", "")
                    if item.get("type") == "command" and old_hook(cmd, agent):
                        item["command"] = cmd = command
                        changed = True
                    commands.append(cmd)
            if command in commands:
                managed = True
                continue
            if any("integrations/hook.py" in cmd or ("bin/taskspace" in cmd and "_hook" in cmd)
                   for cmd in commands):
                raise ValueError(f"Conflicting Taskspace hook for {event}")
            existing.extend(groups)
            changed = True
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Cannot safely merge {path}. {exc}") from exc
    if existing_only and not managed:
        return None
    updated = (json.dumps(config, indent=2) + "\n").encode() if changed else None
    return path, original, updated


def write_hooks(path, original, updated):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete_on_close=False) as file:
        file.write(updated)
        file.close()
        if original is None:
            os.link(file.name, path)
        else:
            if path.read_bytes() != original or path.is_symlink():
                raise ValueError(f"Hooks changed during installation: {path}")
            Path(file.name).replace(path)


def install(agents, dry_run=False, *, include_hooks=True, refresh=False):
    home = Path.home()
    claude = Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude").expanduser()
    codex = Path(os.getenv("CODEX_HOME") or home / ".codex").expanduser()
    folders = {
        "codex": home / ".agents/skills",
        "claude": claude / "skills",
        "opencode": home / ".config/opencode/skills",
        "opencode-v2": home / ".config/opencode/skills",
    }
    command = home / ".local/bin/taskspace"
    if refresh:
        if not command.is_symlink() or command.resolve() != CLI:
            raise ValueError(f"Expected {command} to link to {CLI}. Run install first.")
        # No machine-local manifest is needed. Shared skill folders do not imply
        # that every agent using that folder opted into hooks.
        agents = [
            agent for agent, folder in folders.items()
            if any((folder / name).is_symlink() and (folder / name).resolve() == BASE / "skills" / name
                   for name in SKILLS)
        ]
    else:
        agents = agents or [agent for agent in AGENTS if executable(agent)]
        if not agents:
            raise ValueError("No harness detected. Specify install --agent NAME.")

    # Profiles can share one skills directory through several existing symlinks.
    destinations = sorted({folders[agent].resolve() for agent in agents})
    if not os.access(CLI, os.X_OK):
        raise ValueError("Missing executable bin/taskspace")
    for name in SKILLS:
        if not (BASE / "skills" / name / "SKILL.md").is_file():
            raise ValueError(f"Missing skill: {name}")
    links = {command: CLI}
    obsolete = {}
    for folder in destinations:
        for name in SKILLS:
            links[folder / name] = BASE / "skills" / name
        for suffix in RETIRED_SHORTCUTS:
            link = folder / f"taskspace-{suffix}"
            source = BASE / "skills" / link.name
            if link.is_symlink() and link.readlink() == source:
                obsolete[link] = source

    pending = {}
    conflicts = []
    for link, source in links.items():
        if link.is_symlink() and link.resolve() == source:
            continue
        if link.is_symlink() or link.exists():
            conflicts.append(str(link))
        else:
            pending[link] = source
    if conflicts:
        raise ValueError("Install blocked by existing paths. Nothing changed.\n" + "\n".join(conflicts))

    print(f"Source: {BASE}\nCLI: {command}")
    for folder in destinations:
        print(f"Skills ({len(SKILLS)}): {folder}")
    for link in obsolete:
        print(f"Retire old shortcut: {link}")
    configs = {"codex": codex / "hooks.json", "claude": claude / "settings.json"}
    hooks = []
    for agent, path in configs.items():
        if include_hooks and agent in agents:
            plan = hook_config(agent, path, existing_only=refresh)
            if plan is None:
                continue
            hooks.append(plan)
            print(f"{agent} hooks: {plan[0]} ({'merge needed' if plan[2] else 'already configured'})")
    if dry_run:
        print(f"Would create {len(pending)} links. {len(links) - len(pending)} already linked.")
        return

    created, written, retired = [], [], []
    try:
        for link, source in pending.items():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(source)
            created.append(link)
        for link, source in links.items():
            if not link.is_symlink() or link.resolve(strict=True) != source:
                raise ValueError(f"Could not verify link: {link}")
        for link, source in obsolete.items():
            if link.is_symlink() and link.readlink() == source:
                link.unlink()
                retired.append(link)
        for path, original, updated in hooks:
            if updated:
                write_hooks(path, original, updated)
                written.append((path, original, updated))
                if path.read_bytes() != updated:
                    raise ValueError(f"Could not verify hooks: {path}")
    except (OSError, ValueError):
        for path, original, updated in reversed(written):
            if path.is_symlink() or not path.is_file() or path.read_bytes() != updated:
                continue
            if original is None:
                path.unlink()
            else:
                write_hooks(path, updated, original)
        for link in retired:
            if not link.exists() and not link.is_symlink():
                link.symlink_to(obsolete[link])
        for link in reversed(created):
            if link.is_symlink() and link.readlink() == links[link]:
                link.unlink()
        raise
    print(f"Created {len(created)} links. Verified {len(links)} links.")
    if any(path == configs["codex"].resolve() for path, _, _ in hooks):
        print("Review the Taskspace hooks in Codex with /hooks. Trust settings were not changed.")
    found = shutil.which("taskspace")
    if not found or Path(found).resolve() != CLI:
        print(f"PATH does not select this checkout. Use {command} for Taskspace calls.")
