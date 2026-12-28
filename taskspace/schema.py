"""Workspace layout and transactional upgrades. Existing .ats databases stay in place."""

from pathlib import Path

VERSION = 2


def database(root):
    for folder in ("state", ".ats"):
        path = root / folder / "state.sqlite3"
        if path.is_file():
            return path
    return None


def initialize(root):
    if database(root) or any(
        (root / name).exists() for name in ("state", "context", ".ats")
    ):
        raise ValueError(
            "Workspace or state/context directory already exists. Use an empty folder."
        )
    for name in ("state", "context"):
        folder = root / name
        folder.mkdir(mode=0o700, parents=True)
        (folder / ".gitignore").write_text("*\n")
    return root / "state/state.sqlite3"


def prepare(db, path: Path, goal, now, create):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == VERSION and not create:
        return False
    if version != 0:
        raise ValueError(f"Unsupported taskspace schema version {version}")
    if create:
        db.execute("PRAGMA journal_mode=WAL")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] == VERSION:
            return False  # Another worker upgraded this database while we waited.
        if create:
            db.execute("""CREATE TABLE sessions(
                id TEXT PRIMARY KEY, name TEXT, parent TEXT, agent TEXT,
                terminal TEXT, cwd TEXT, state TEXT, seen INTEGER, target TEXT DEFAULT '',
                snapshot TEXT DEFAULT '', cursor INTEGER DEFAULT 0,
                assignment TEXT, partial INTEGER DEFAULT 0)""")
            db.execute("""CREATE TABLE events(
                seq INTEGER PRIMARY KEY, ts INTEGER, sid TEXT, kind TEXT, message TEXT)""")
            db.execute("CREATE INDEX by_session ON events(sid,kind,seq)")
        elif path.parent.name != ".ats":
            raise ValueError(f"Unrecognized workspace database: {path}")
        db.execute("""CREATE TABLE assignments(
            id TEXT PRIMARY KEY, task TEXT NOT NULL, owner TEXT NOT NULL,
            progress TEXT DEFAULT 'open', updated INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE decisions(
            seq INTEGER PRIMARY KEY, topic TEXT, superseded_by INTEGER)""")
        db.execute("""CREATE TABLE repositories(
            name TEXT PRIMARY KEY, source TEXT UNIQUE, checkout TEXT UNIQUE)""")
        db.execute("""CREATE TABLE worktrees(
            path TEXT PRIMARY KEY, repository TEXT, branch TEXT)""")
        db.execute("CREATE INDEX by_kind ON events(kind,seq)")
        if not create:
            # The old task column is preserved as a snapshot; new work lives in assignments.
            db.execute("ALTER TABLE sessions ADD COLUMN assignment TEXT")
            db.execute("ALTER TABLE sessions ADD COLUMN partial INTEGER DEFAULT 0")
            db.execute("""INSERT INTO assignments
                SELECT id,task,id,CASE WHEN state='blocked' THEN 'blocked' ELSE 'open' END,
                       coalesce((SELECT max(seq) FROM events WHERE sid=sessions.id),0)
                FROM sessions WHERE agent!='probe'""")
            db.execute("UPDATE sessions SET assignment=id WHERE agent!='probe'")
            db.execute("UPDATE sessions SET state='closed' WHERE state='done'")
            db.execute("UPDATE sessions SET state='running' WHERE state='blocked'")
            context = path.with_name("CONTEXT.md")
            goal = context.read_text() if context.is_file() else ""
        db.execute("CREATE INDEX by_assignment ON sessions(assignment)")
        db.execute(
            "INSERT INTO events(ts,sid,kind,message) VALUES(?, 'user','goal',?)",
            (now, goal),
        )
        db.execute(f"PRAGMA user_version={VERSION}")
    return True
