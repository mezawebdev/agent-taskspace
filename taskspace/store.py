"""One independent, local event log per task. SQLite serializes concurrent writers."""

import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import context, schema
from .context import display_state, event_line


def stamp():
    return int(time.time())


def git_snapshot(cwd):
    """Capture branch, commit and filenames only. Never capture file contents."""

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=8,
        ).strip()

    try:
        entries = git(
            "status", "--porcelain", "-b", "--untracked-files=normal"
        ).splitlines()
        head = git("rev-parse", "--short", "HEAD")
        return " · ".join(
            [
                head,
                *entries[:10],
                *([f"+{len(entries) - 10} more"] if len(entries) > 10 else []),
            ]
        )[:800]
    except (subprocess.SubprocessError, OSError):
        return ""


class Space:
    def __init__(self, root, create=False, goal=""):
        self.root = Path(root).resolve()
        path = schema.initialize(self.root) if create else schema.database(self.root)
        if not path:
            raise ValueError(
                f"No taskspace at {self.root}. Use taskspace init or taskspace -w NAME status."
            )
        self.meta = path.parent
        self.context = self.meta if self.meta.name == ".ats" else self.root / "context"
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        if schema.prepare(self.db, path, goal, stamp(), create):
            self.render()

    def render(self):
        # A failed cache refresh must not turn a committed note into a failed command.
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                documents = context.documents(self)
                context.write(self.context, documents)
                return documents["BRIEF.md"]
        except (OSError, sqlite3.Error) as exc:
            print(
                f"taskspace: context refresh failed: {exc}. Retry with taskspace brief.",
                file=sys.stderr,
            )
            return None

    def session(self, sid):
        row = self.db.execute(
            """SELECT coalesce(a.task,'') AS task, a.progress, a.owner, s.*
            FROM sessions s LEFT JOIN assignments a ON a.id=s.assignment WHERE s.id=?""",
            (sid,),
        ).fetchone()
        if not row:
            raise ValueError(f"Unknown session {sid}")
        return row

    def assignment(self, aid):
        row = self.db.execute("SELECT * FROM assignments WHERE id=?", (aid,)).fetchone()
        if not row:
            raise ValueError(f"Unknown assignment {aid}")
        return row

    def _event(self, sid, kind, text):
        return self.db.execute(
            "INSERT INTO events(ts,sid,kind,message) VALUES(?,?,?,?)",
            (stamp(), sid, kind, text),
        ).lastrowid

    def register(self, name, parent, task, agent, terminal, cwd, sid=None, resume=None):
        sid = sid or uuid.uuid4().hex[:10]
        aid = resume or (sid if agent != "probe" else None)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if resume:
                assignment = self.assignment(resume)
                owner = self.session(assignment["owner"])
                if display_state(owner) in ("running", "starting"):
                    raise ValueError(
                        f"Assignment {aid} is active in session {owner['id']}"
                    )
                task = assignment["task"]
            summary = context.clip(" ".join(task.split()), 300)
            seq = self._event(
                sid,
                "assigned",
                f"{name} · {agent} · {summary} (taskspace show {aid})"
                if aid
                else "Terminal probe",
            )
            if resume:
                self.db.execute(
                    """UPDATE assignments SET owner=?,updated=?,
                    progress=CASE WHEN progress='blocked' THEN 'blocked' ELSE 'open' END
                    WHERE id=?""",
                    (sid, seq, aid),
                )
            elif aid:
                self.db.execute(
                    "INSERT INTO assignments(id,task,owner,updated) VALUES(?,?,?,?)",
                    (aid, task, sid, seq),
                )
            # The brief covers pre-registration history. Queue everything published
            # after this point, including events arriving during terminal startup.
            self.db.execute(
                """INSERT INTO sessions(id,name,parent,assignment,agent,terminal,cwd,state,seen,cursor)
                VALUES (?,?,?,?,?,?,?,'starting',?,?)""",
                (sid, name, parent, aid, agent, terminal, str(cwd), stamp(), seq),
            )
        self.render()
        return sid

    def publish(self, sid, kind, message, *, topic=None, supersedes=()):
        if kind == "done":  # Older callers can still supply a progress report.
            kind = "checkpoint"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.session(sid) if sid != "user" else None
            if row and row["terminal"] == "chat" and row["state"] != "running":
                raise ValueError("This chat is detached. Join the assignment again.")
            if (
                row
                and row["assignment"]
                and row["owner"] != sid
                and kind not in ("closed", "failed")
            ):
                raise ValueError("Assignment has been handed off to another session")
            if kind == "decision":
                replacement = ", ".join(f"#{n}" for n in supersedes)
                if replacement:
                    message = f"Supersedes {replacement}: {message}"
                if topic:
                    message = f"[{topic}] {message}"
            seq = self._event(sid, kind, message)
            if kind == "decision":
                for old in supersedes:
                    changed = self.db.execute(
                        "UPDATE decisions SET superseded_by=? WHERE seq=? AND superseded_by IS NULL",
                        (seq, old),
                    )
                    if not changed.rowcount:
                        raise ValueError(
                            f"Decision #{old} is missing or already superseded. Review taskspace decisions."
                        )
                self.db.execute(
                    "INSERT INTO decisions(seq,topic) VALUES(?,?)", (seq, topic)
                )
            if kind in ("blocked", "running"):
                if not row or not row["assignment"]:
                    raise ValueError("Specify a session with --session ID")
                if display_state(row) != "running":
                    raise ValueError(
                        f"Session is not live. Use taskspace start --from {row['assignment']}"
                    )
                progress = "open" if kind == "running" else kind
                self.db.execute(
                    "UPDATE assignments SET progress=?,updated=? WHERE id=?",
                    (progress, seq, row["assignment"]),
                )
            elif kind == "checkpoint" and row:
                self.db.execute(
                    "UPDATE assignments SET updated=? WHERE id=?",
                    (seq, row["assignment"]),
                )
            elif kind in ("closed", "failed"):
                self.db.execute(
                    "UPDATE sessions SET state=?,seen=? WHERE id=?",
                    (kind, stamp(), sid),
                )
        self.render()
        return seq

    def claim(self, sid):
        with self.db:
            updated = self.db.execute(
                """UPDATE sessions SET state='running',seen=?
                WHERE id=? AND state='starting'
                AND (assignment IS NULL OR id=(SELECT owner FROM assignments WHERE id=sessions.assignment))""",
                (stamp(), sid),
            )
            if not updated.rowcount:
                raise ValueError("Launch already claimed or cancelled")
            self._event(sid, "connected", self.session(sid)["name"])
        self.render()

    def heartbeat(self, sid):
        row = self.session(sid)
        joined = row["terminal"] == "chat"
        if not joined and row["state"] != "running":
            return
        git = git_snapshot(row["cwd"])
        with self.db:
            # A chat may have been idle long enough for another agent to take over.
            # Renew its lease only if it still owns the assignment.
            updated = self.db.execute(
                """UPDATE sessions SET seen=?,snapshot=? WHERE id=? AND state='running'
                AND (assignment IS NULL OR id=(SELECT owner FROM assignments WHERE id=sessions.assignment))""",
                (stamp(), git, sid),
            )
            if not updated.rowcount:
                if joined:
                    raise ValueError(
                        "Chat detached or handed off. Use taskspace leave."
                    )
                return
            if git and git != row["snapshot"]:
                self._event(sid, "git", git)
        if git != row["snapshot"]:
            self.render()

    def activity(self, after=0, limit=None, skip=""):
        sql = """SELECT e.*, COALESCE(s.name,'user') AS label FROM events e
                 LEFT JOIN sessions s ON e.sid=s.id WHERE e.seq>? AND e.sid!=?"""
        if limit:
            return list(
                reversed(
                    self.db.execute(
                        sql + " ORDER BY e.seq DESC LIMIT ?", (after, skip, limit)
                    ).fetchall()
                )
            )
        return self.db.execute(sql + " ORDER BY e.seq", (after, skip)).fetchall()

    @contextmanager
    def updates(self, sid, *, limit=10, budget=4000, peek=False):
        """Yield a page before advancing its cursor. An interrupted write can replay, never skip."""
        row = self.session(sid)
        cursor, partial = row["cursor"], row["partial"]
        rows = self.db.execute(
            """SELECT e.*,coalesce(s.name,'user') AS label FROM events e
            LEFT JOIN sessions s ON e.sid=s.id
            WHERE e.seq>? AND e.sid!=? AND e.kind NOT IN ('git','connected')
              AND (s.agent IS NULL OR s.agent!='probe')
            ORDER BY e.seq LIMIT ?""",
            (cursor, sid, limit + 1),
        ).fetchall()
        lines = []
        for event in rows[:limit]:
            header = event_line(event, message="")
            remaining = event["message"][partial:]
            available = budget - len(header) - 1
            if available <= 0:
                break
            chunk = remaining[:available]
            lines.append(header + chunk)
            budget -= len(lines[-1]) + 1
            if len(chunk) < len(remaining):
                partial += len(chunk)
                break
            cursor, partial = event["seq"], 0
        if rows and cursor < rows[-1]["seq"]:
            lines.append("[More pending. Run taskspace updates to continue.]")
        yield "\n".join(lines)
        if lines and not peek:
            with self.db:
                # Other consumers can finish first. Never overwrite a newer cursor.
                self.db.execute(
                    """UPDATE sessions SET cursor=?,partial=?
                    WHERE id=? AND cursor=? AND partial=?""",
                    (cursor, partial, sid, row["cursor"], row["partial"]),
                )

    def status(self, limit=16):
        lines = [f"{self.root.name}  ·  {self.root}"]
        rows = self.db.execute("""SELECT coalesce(a.task,'') AS task,a.progress,a.owner,s.*
            FROM sessions s LEFT JOIN assignments a ON s.assignment=a.id
            ORDER BY s.rowid DESC""").fetchall()
        active = [r for r in rows if display_state(r) in ("starting", "running")]
        recent = [r for r in rows if r not in active][: max(0, limit - len(active))]
        for r in active + recent:
            parent = f" ← {r['parent']}" if r["parent"] else ""
            place = r["terminal"] + ("/" + r["target"] if r["target"] else "")
            task = " ".join(r["task"].split())[:115]
            detail = "probe"
            if r["assignment"]:
                label = ""
                if r["owner"] != r["id"]:
                    label = " · handed off"
                elif r["progress"] == "blocked":
                    label = " · blocked"
                detail = f"{r['assignment']}{label} · {task}"
            lines.append(
                f"{display_state(r):9} {r['id']}  {r['name']} · {r['agent']} · {place}{parent}\n"
                f"           {detail}\n           {r['cwd']}"
            )
        return "\n".join(lines) if rows else lines[0] + "\nNo sessions yet."

    def brief(self):
        with self.db:
            self.db.execute("BEGIN")
            return context.brief(self)

    def wait(self, sid, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            row = self.session(sid)
            state = display_state(row)
            # A resumed assignment may already have a blocker or a checkpoint.
            # Only reports from this launch can satisfy its wait.
            if row["owner"] == sid and state != "failed":
                if row["progress"] == "blocked" and self.db.execute(
                    "SELECT 1 FROM events WHERE sid=? AND kind='blocked' LIMIT 1",
                    (sid,),
                ).fetchone():
                    return "blocked"
                if self.db.execute(
                    "SELECT 1 FROM events WHERE sid=? AND kind='checkpoint' LIMIT 1",
                    (sid,),
                ).fetchone():
                    return "checkpoint"
            if state not in ("starting", "running"):
                return state
            time.sleep(0.5)
        raise ValueError(f"{sid}: wait timed out. Session was left in place.")
