"""Human-readable views of task memory. No repository contents or transcripts."""

import tempfile
import time
from pathlib import Path


def display_state(row):
    if row["state"] in ("starting", "running") and time.time() - row["seen"] > 90:
        return "stale"
    return row["state"]


def event_line(row, message=None):
    clock = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(row["ts"]))
    text = row["message"] if message is None else message
    # Keep historical events intact while presenting old reports as checkpoints.
    kind = "checkpoint" if row["kind"] == "done" else row["kind"]
    return f"#{row['seq']} {clock} {row['label']} [{row['sid']}] {kind}  {text}"


def clip(text, size):
    """Keep conclusions and next actions, which are often at the end."""
    if len(text) <= size:
        return text
    return text[: size // 2 - 4] + " […] " + text[-(size // 2 - 4) :]


def section(entries, budget, command):
    lines = []
    for entry in entries:
        if len(entry) > budget:
            lines.append(f"More available: `{command}`")
            break
        lines.append(entry)
        budget -= len(entry) + 1
    return "\n".join(lines) or "(none)"


def decisions(db, *, compact=False):
    rows = db.execute("""SELECT e.*,coalesce(s.name,'user') AS label,d.topic,
        count(*) OVER (PARTITION BY d.topic) AS alternatives
        FROM decisions d JOIN events e ON e.seq=d.seq LEFT JOIN sessions s ON s.id=e.sid
        WHERE d.superseded_by IS NULL ORDER BY e.seq DESC""")
    for row in rows:
        prefix = ""
        if row["topic"] and row["alternatives"] > 1:
            prefix = f"[CONFLICT: {row['topic']}] "
        line = prefix + event_line(row)
        yield clip(line, 800) if compact else line


def assignments(db, *, aid=None, compact=False):
    sql = """SELECT a.*,s.name,s.agent,s.state,s.seen,s.cwd,s.snapshot
             FROM assignments a JOIN sessions s ON s.id=a.owner"""
    if aid:
        rows = db.execute(sql + " WHERE a.id=?", (aid,))
    else:
        rows = db.execute(sql + " ORDER BY a.updated DESC")
    for row in rows:
        blocked = row["progress"] == "blocked"
        text = row["task"] or "Awaiting direction"
        info = f"{row['name']} ({row['agent']}, {display_state(row)}, session {row['owner']})"
        lines = [
            f"### {row['id']} · {'blocked · ' if blocked else ''}{info}",
            clip(text, 400) if compact else text,
            f"Checkout: {row['cwd']}",
        ]
        if row["snapshot"]:
            lines.append(
                f"Git: {clip(row['snapshot'], 250) if compact else row['snapshot']}"
            )
        if row["state"] == "failed":
            error = db.execute(
                "SELECT message FROM events WHERE sid=? AND kind='failed' ORDER BY seq DESC LIMIT 1",
                (row["owner"],),
            ).fetchone()
            if error:
                lines.append("Failure: " + error["message"])
        report = db.execute(
            """SELECT e.*,s.name AS label FROM events e
            JOIN sessions s ON s.id=e.sid WHERE s.assignment=?
            AND e.kind IN ('checkpoint','done') ORDER BY e.seq DESC LIMIT 1""",
            (row["id"],),
        ).fetchone()
        blocker = None
        if blocked:
            blocker = db.execute(
                """SELECT e.*,s.name AS label FROM events e
                JOIN sessions s ON s.id=e.sid WHERE s.assignment=?
                AND e.kind='blocked' ORDER BY e.seq DESC LIMIT 1""",
                (row["id"],),
            ).fetchone()
        for latest in (report, blocker):
            if latest:
                line = event_line(latest)
                lines.append(clip(line, 1100) if compact else line)
        # Omit idle discussions with no assignment or progress to hand off.
        if (
            not aid
            and not row["task"]
            and not blocked
            and not report
            and display_state(row) in ("closed", "stale")
        ):
            continue
        yield "\n".join(lines)


def objective(db):
    return db.execute(
        "SELECT message FROM events WHERE kind='goal' ORDER BY seq DESC LIMIT 1"
    ).fetchone()[0]


def checkpoint(db):
    row = db.execute("""SELECT *, 'user' AS label FROM events
        WHERE sid='user' AND kind='checkpoint' ORDER BY seq DESC LIMIT 1""").fetchone()
    return "\n\n## Workspace checkpoint\n" + event_line(row) if row else ""


def tasks(db):
    progress = "\n\n".join(assignments(db)) or "(none)"
    return (
        f"# Task\n\n{objective(db)}{checkpoint(db)}"
        f"\n\n## Assignments and progress\n{progress}"
    )


def brief(space):
    db = space.db
    notes = db.execute("""SELECT e.*,coalesce(s.name,'user') AS label FROM events e
        LEFT JOIN sessions s ON s.id=e.sid WHERE kind='note' ORDER BY e.seq DESC LIMIT 10""")
    checkouts = db.execute("SELECT name,checkout FROM repositories ORDER BY name")
    repos = section(
        (f"{r['name']}: {r['checkout']}" for r in checkouts), 1200, "taskspace repos"
    )
    rules = section(decisions(db, compact=True), 3500, "taskspace decisions")
    progress = section(assignments(db, compact=True), 10200, "taskspace tasks")
    findings = section((clip(event_line(r), 650) for r in notes), 2500, "taskspace log")
    return (
        f"# {space.root.name} · task brief\n\n{clip(objective(db), 2200)}{clip(checkpoint(db), 1200)}"
        f"\n\n## Repositories\n{repos}\n\n## Active decisions\n{rules}"
        f"\n\n## Assignments and progress\n{progress}"
        f"\n\n## Recent findings\n{findings}\n\n"
        "Full details: `taskspace show ASSIGNMENT`, `taskspace log --id N` or `taskspace tasks`."
    )


def documents(space):
    return {
        "TASK.md": tasks(space.db),
        "DECISIONS.md": "# Active decisions\n\n"
        + ("\n\n".join(decisions(space.db)) or "(none)"),
        "BRIEF.md": brief(space),
    }


def write(folder, documents):
    if not folder.exists():
        folder.mkdir(mode=0o700)
        (folder / ".gitignore").write_text("*\n")
    for name, text in documents.items():
        target = folder / name
        data = (
            "<!-- Generated by taskspace. Update through the CLI. -->\n" + text + "\n"
        )
        if target.is_file() and target.read_bytes() == data.encode():
            continue
        with tempfile.NamedTemporaryFile(
            mode="w", dir=folder, delete_on_close=False
        ) as out:
            out.write(data)
            out.close()
            Path(out.name).replace(target)
