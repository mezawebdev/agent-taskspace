"""Local repositories and their task-specific Git checkouts."""

import subprocess
import uuid
from pathlib import Path


def git(cwd, *args):
    # rev-parse returns a path on stdout. Git warnings must stay out of it.
    return subprocess.check_output(
        ["git", "-C", str(cwd), *args], text=True, stderr=subprocess.PIPE
    ).strip()


def sources(paths):
    repos = {}
    for path in paths:
        source = Path(path).expanduser().resolve()
        git(source, "rev-parse", "--verify", "HEAD")
        if not source.name or source.name in repos:
            raise ValueError(f"Repository names must be distinct: {source.name}")
        repos[source.name] = source
    return repos


def chat_checkout(requested):
    """Select the source and whether an independent checkout preserves this chat's files."""
    if requested:
        cwd = requested.expanduser().resolve()
        if not cwd.is_dir():
            raise ValueError(f"Missing checkout: {cwd}")
        return cwd, False
    cwd = Path.cwd()
    try:
        top = Path(git(cwd, "rev-parse", "--show-toplevel")).resolve()
    except subprocess.CalledProcessError:
        return cwd, False
    # Keep existing linked worktrees, uncommitted files and unborn repositories intact.
    if (top / ".git").is_file() or git(top, "status", "--porcelain", "-uall"):
        return top, False
    try:
        git(top, "rev-parse", "--verify", "HEAD")
    except subprocess.CalledProcessError:
        return top, False
    return top, True


def worktree(space, source, label, *, repository=None, destination=None):
    if repository is None:
        top = Path(git(source, "rev-parse", "--show-toplevel")).resolve()
        known = space.db.execute(
            "SELECT repository FROM worktrees WHERE path=?", (str(top),)
        ).fetchone()
        repository = known[0] if known else top.name
    dest = destination or space.root / "repositories" / repository / "worktrees" / label
    branch = f"taskspace/{label}-{uuid.uuid4().hex[:6]}"
    git(source, "worktree", "add", "-b", branch, str(dest), "HEAD")
    with space.db:
        if label == "main":
            space.db.execute(
                "INSERT INTO repositories VALUES(?,?,?)",
                (repository, str(source), str(dest)),
            )
        space.db.execute(
            "INSERT INTO worktrees VALUES(?,?,?)", (str(dest), repository, branch)
        )
    space.render()
    return dest


def checkout(space, requested=None, repository=None):
    if requested:
        cwd = requested.expanduser().resolve()
    elif repository:
        row = space.db.execute(
            "SELECT checkout FROM repositories WHERE name=?", (repository,)
        ).fetchone()
        if not row:
            raise ValueError(f"Unknown repository {repository}. Use taskspace repos.")
        cwd = Path(row[0])
    elif space.root in Path.cwd().parents and Path.cwd().relative_to(space.root).parts[
        0
    ] not in ("context", "state", ".ats"):
        cwd = Path.cwd()
    elif (space.root / "worktrees/main").is_dir():
        cwd = space.root / "worktrees/main"  # v0.1
    else:
        rows = space.db.execute("SELECT checkout FROM repositories").fetchall()
        if len(rows) > 1:
            raise ValueError(
                "Select a repository with --repo NAME or --cwd PATH. Use taskspace repos."
            )
        cwd = Path(rows[0][0]) if rows else space.root
    if not cwd.is_dir():
        raise ValueError(f"Missing checkout: {cwd}")
    return cwd
