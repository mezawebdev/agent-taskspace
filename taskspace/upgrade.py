"""Explicit release checks and fast-forward upgrades of the linked checkout."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .adapters import BASE, CLI

REPO = "github.com/mezawebdev/agent-taskspace"
NUMBER = r"(0|[1-9][0-9]*)"
TAG = re.compile(rf"refs/tags/v{NUMBER}\.{NUMBER}\.{NUMBER}")


def git(*args, options=()):
    # An agent may be calling from a different repository or even a Git hook.
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    return subprocess.run(
        ["git", *options, *args], cwd=BASE, env=env, check=True,
        capture_output=True, text=True, timeout=60,
    ).stdout.strip()


def latest():
    if Path(git("rev-parse", "--show-toplevel")).resolve() != BASE:
        raise ValueError("Taskspace needs its own Git clone to check releases.")
    url = git("config", "--get-all", "remote.origin.url").rstrip("/").removesuffix(".git")
    if url not in (f"https://{REPO}", f"git@{REPO.replace('/', ':', 1)}", f"ssh://git@{REPO}"):
        raise ValueError(f"Expected Taskspace origin to point to {REPO}.")
    options = ()
    query = ("ls-remote", "origin", "refs/heads/main", "refs/tags/v*")
    try:
        refs = git(*query)
    except subprocess.CalledProcessError:
        if not url.startswith("https:") or not shutil.which("gh"):
            raise
        # Private HTTPS clones may rely on GitHub CLI. Keep this process-local.
        options = ("-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential")
        refs = git(*query, options=options)
    hashes = {ref: sha for sha, ref in (line.split() for line in refs.splitlines())}
    versions = {
        tuple(map(int, match.groups())): ref
        for ref in hashes if (match := TAG.fullmatch(ref))
    }
    if not versions:
        print("No stable releases found.")
        return None
    version = max(versions)
    ref = versions[version]
    tag = ref.removeprefix("refs/tags/")
    print(f"Latest stable: {tag}")
    current = tuple(map(int, __version__.split(".")))
    if version <= current:
        print("Already up to date." if version == current else "Installed version is newer.")
        return None
    print(f"Update available: v{__version__} -> {tag}")
    # Annotated tags have a separate peeled commit in ls-remote.
    return tag, hashes.get(ref + "^{}", hashes[ref]), hashes.get("refs/heads/main"), options


def check_version():
    print(f"Installed: v{__version__}", flush=True)
    try:
        if latest():
            print("Ask your agent to upgrade Taskspace.")
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Release check unavailable. Check the Taskspace clone, origin and Git access.") from exc


def clean_main():
    if git("branch", "--show-current") != "main":
        raise ValueError("Upgrade requires the Taskspace main branch.")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError(f"Local changes in {BASE}. Resolve them before upgrading.")
    return git("rev-parse", "HEAD")


def refresh(*args):
    subprocess.run([sys.executable, "-IB", str(CLI), "install", "--refresh", *args],
                   cwd=BASE, check=True)


def upgrade(dry_run):
    print(f"Source: {BASE}\nInstalled: v{__version__}", flush=True)
    head = clean_main()
    release = latest()
    if not release:
        return
    tag, commit, main, options = release
    if not main:
        raise ValueError("Missing origin/main. Cannot verify the release.")
    print(f"Target: {tag} ({commit[:12]})", flush=True)
    refresh("--dry-run")
    if dry_run:
        print("Preview only. Upgrade will verify ancestry and refresh the existing installation.")
        return

    git("fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head",
        "origin", "refs/heads/main", f"refs/tags/{tag}", options=options)
    try:
        git("merge-base", "--is-ancestor", head, commit)
        git("merge-base", "--is-ancestor", commit, main)
    except subprocess.CalledProcessError as exc:
        raise ValueError("Release must fast-forward this checkout and belong to origin/main.") from exc
    expected = tag[1:]
    package = git("show", f"{commit}:taskspace/__init__.py")
    if f'__version__ = "{expected}"' not in package.splitlines():
        raise ValueError(f"Release tag {tag} does not match the package version.")
    if clean_main() != head:
        raise ValueError("Taskspace changed during upgrade. Retry after checking the checkout.")
    git("merge", "--ff-only", "--no-overwrite-ignore", commit)
    try:
        # Run the new installer in a fresh interpreter, avoiding stale imported code.
        version = subprocess.check_output([sys.executable, "-IB", str(CLI), "--version"],
                                          cwd=BASE, text=True).strip()
        if version != f"agent-taskspace {expected}" or git("rev-parse", "HEAD") != commit:
            raise ValueError("Release verification failed.")
        refresh("--dry-run")
        refresh()
        refresh("--dry-run")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError(f"Checkout advanced to {tag}, but installation verification failed. "
                         "Resolve the issue and run taskspace install --refresh.") from exc
    print(f"Upgraded Taskspace to {tag}.")
