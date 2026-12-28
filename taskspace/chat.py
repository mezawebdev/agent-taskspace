"""Bind a normally opened harness chat to a Taskspace session across shell calls."""

import hashlib
import json
import os
import shlex
from contextlib import contextmanager
from tempfile import NamedTemporaryFile


class Chat:
    def __init__(self, home, *, identity=None):
        self.root = os.getenv("TASKSPACE_ROOT") or os.getenv("ATS_ROOT")
        self.sid = os.getenv("TASKSPACE_SESSION") or os.getenv("ATS_SESSION")
        self.agent = self.path = None
        if self.sid:
            return  # A launched worker always uses its own environment.
        identities = [
            (agent, os.environ[key])
            for agent, key in (
                ("claude", "CLAUDE_CODE_SESSION_ID"),
                ("opencode-v2", "OPENCODE_SESSION_ID"),
                ("codex", "CODEX_THREAD_ID"),
            )
            if os.getenv(key)
        ]
        if identity:
            # Command hooks supply the harness and native thread ID directly.
            identities = [identity]
        if len(identities) != 1:
            return  # No stable identity: the skill must use the explicit prefix.
        self.agent, native = identities[0]
        key = hashlib.sha256(f"{self.agent}:{native}".encode()).hexdigest()
        self.path = home / ".sessions" / f"{key}.json"
        try:
            binding = json.loads(self.path.read_text())
        except FileNotFoundError:
            return
        self.root, self.sid = binding["root"], binding["session"]

    @contextmanager
    def bind(self, root, sid):
        """Reserve this chat once, even if two tool calls try to join concurrently."""
        if self.sid:
            raise ValueError(f"Already in session {self.sid} at {self.root}")
        if not self.path:
            yield
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Publish a complete pointer without overwriting a concurrent join.
        with NamedTemporaryFile(mode="w", dir=self.path.parent) as file:
            json.dump({"root": str(root), "session": sid}, file)
            file.flush()
            os.link(file.name, self.path)
        try:
            yield
        except BaseException:
            self.leave()
            raise

    def leave(self):
        if self.path:
            self.path.unlink(missing_ok=True)

    def prefix(self, root, sid):
        if self.path:
            return "taskspace"
        return (
            f"TASKSPACE_ROOT={shlex.quote(str(root))} TASKSPACE_SESSION={sid} taskspace"
        )


def details(space, sid):
    row = space.session(sid)
    blocker = " · blocked" if row["progress"] == "blocked" else ""
    return (
        f"Current session: {sid} · assignment: {row['assignment']}{blocker}\n"
        f"Workspace: {space.root}\nCheckout: {row['cwd']}"
    )
