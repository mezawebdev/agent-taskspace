import concurrent.futures
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from taskspace.store import Space

CLI = Path(__file__).resolve().parents[1] / "bin" / "taskspace"


class TestTaskspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="taskspace test ' ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.root = self.base / "spaces" / "checkout"
        self.env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(
                (
                    "TASKSPACE_",
                    "ATS_",
                    "CMUX_",
                    "HERDR_",
                    "CLAUDE_CODE_SESSION_ID",
                    "OPENCODE_SESSION_ID",
                    "CODEX_THREAD_ID",
                    "CODEX_HOME",
                    "CLAUDE_CONFIG_DIR",
                )
            )
        }
        self.env.update(
            HOME=str(self.base),
            TASKSPACE_HOME=str(self.base / "spaces"),
            TEST_ROOT=str(self.base),
            PATH=f"{self.bin}:{self.env['PATH']}",
            PYTHONDONTWRITEBYTECODE="1",
        )
        # These executables stand in for the external harnesses. The taskspace worker is real.
        fake = """#!/usr/bin/env python3.15
import os,sys,json,subprocess
from pathlib import Path
folder=Path(os.environ["TEST_ROOT"])
if Path(sys.argv[0]).name=="opencode":
    assert sys.argv[1]=="--prompt"
assert os.environ["TASKSPACE_SESSION"]
for skill in ("taskspace-checkpoint","taskspace-dispatch"):
    assert (Path(os.environ["TASKSPACE_SKILLS"])/skill/"SKILL.md").is_file()
if Path(sys.argv[0]).name=="claude":
    settings=json.loads(sys.argv[sys.argv.index("--settings")+1])
    command=settings["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
    subprocess.run(["taskspace","note","New insight"],env={k:v for k,v in os.environ.items() if k!="TASKSPACE_SESSION"},check=True)
    event=json.dumps({"session_id":"test-claude","hook_event_name":"UserPromptSubmit"}).encode()
    report=json.loads(subprocess.check_output(["/bin/sh","-c",command],input=event))
    assert "New insight" in report["hookSpecificOutput"]["additionalContext"]
    assert not subprocess.check_output(["/bin/sh","-c",command],input=event)
(folder/"prompt").write_text(sys.argv[-1])
(folder/"cwd").write_text(str(Path.cwd()))
subprocess.run(["taskspace","checkpoint","Review passed"],check=True)
"""
        for tool in ("claude", "codex", "opencode"):
            self.tool(tool, fake)
        terminal = r"""#!/usr/bin/env python3.15
from pathlib import Path
import json,os,sys,subprocess
args=sys.argv[1:]
with (Path(os.environ["TEST_ROOT"])/"trace").open("a") as f:
    f.write(json.dumps(sys.argv)+"\n")
if os.getenv("FAIL")=="yes":
    sys.exit("offline")
if args[0] in ("new-split","new-surface"):
    assert "--json" in args
    cmd=args[args.index("--command")+1]
    subprocess.run(["/bin/sh","-c",cmd],check=True,capture_output=True)
    if args[0]=="new-surface":
        print(json.dumps({"workspace_id":"workspace:4","surface_ref":"surface:38"}))
    else:
        print("OK surface:38 pane:8 workspace:4")
elif args[:2] in (["tab","create"],["pane","split"]):
    key="root_pane" if args[0]=="tab" else "pane"
    print(json.dumps({"result":{key:{"pane_id":"w1:p4"}}}))
elif args[:2]==["pane","run"]:
    assert args[2]=="w1:p4"
    subprocess.run(["/bin/sh","-c",args[3]],check=True,capture_output=True)
"""
        for tool in ("cmux", "herdr"):
            self.tool(tool, terminal)
        self.cli("create", "checkout", "--goal", "Restore declined payments")

    def tool(self, name, source):
        path = self.bin / name
        path.write_text(source)
        path.chmod(0o755)

    def cli(self, *args, env=None, cwd=None, ok=True):
        result = subprocess.run(
            [str(CLI), *args],
            check=False,
            cwd=cwd or (self.root if self.root.exists() else self.base),
            env={**self.env, **(env or {})},
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(
            result.returncode == 0, ok, (args, result.stdout, result.stderr)
        )
        return result.stdout if ok else result.stderr

    def trace(self):
        return [
            json.loads(line)[1:]
            for line in (self.base / "trace").read_text().splitlines()
        ]

    def test_install_from_clone_and_reinstall_with_shared_skills(self):
        home = self.base / "profile"
        env = {"HOME": str(home), "PATH": f"{home}/.local/bin:{self.env['PATH']}"}
        shared = home / "shared skills"
        shared.mkdir(parents=True)
        for directory in (".agents", ".claude", ".config/opencode"):
            root = home / directory
            root.mkdir(parents=True)
            (root / "skills").symlink_to(shared)
        skills = {"taskspace", "taskspace-checkpoint", "taskspace-dispatch"}
        local = CLI.parents[1] / ".claude/skills/taskspace/SKILL.md"
        self.assertTrue(local.samefile(CLI.parents[1] / "skills/taskspace/SKILL.md"))
        preview = self.cli("install", "--dry-run", env=env, cwd=CLI.parents[1])
        self.assertIn(f"Would create {len(skills) + 1} links", preview)
        self.assertFalse((home / ".local").exists())
        self.assertFalse(list(shared.iterdir()))
        self.cli("install", env=env, cwd=CLI.parents[1])
        self.assertEqual({path.name for path in shared.iterdir()}, skills)
        for skill in skills:
            link = shared / skill
            self.assertTrue(link.is_symlink())
            self.assertTrue(link.samefile(CLI.parents[1] / "skills" / skill))
        command = home / ".local/bin/taskspace"
        self.assertTrue(command.is_symlink())
        self.assertTrue(command.samefile(CLI))
        version = subprocess.check_output(
            ["taskspace", "--version"], cwd=home, env={**self.env, **env}, text=True
        )
        self.assertIn("agent-taskspace", version)
        self.assertIn("Created 0 links", self.cli("install", env=env, cwd=home))
        self.assertFalse((home / "state").exists())

    def test_upgrade_only_retires_shortcuts_from_this_checkout(self):
        folder = self.base / ".agents/skills"
        folder.mkdir(parents=True)
        old = folder / "taskspace-brief"
        old.symlink_to(CLI.parents[1] / "skills" / old.name)
        other = folder / "taskspace-start"
        other.symlink_to(self.base / "another-checkout")
        custom = folder / "taskspace-review"
        custom.symlink_to(CLI.parents[1] / "skills" / custom.name)
        (folder / "taskspace-status").mkdir()
        args = ("install", "--agent", "codex", "--no-hooks")
        self.assertIn(str(old), self.cli(*args, "--dry-run"))
        self.assertTrue(old.is_symlink())
        self.cli(*args)
        self.assertFalse(old.is_symlink())
        self.assertTrue(other.is_symlink())
        self.assertTrue(custom.is_symlink())
        self.assertTrue((folder / "taskspace-status").is_dir())
        self.assertFalse((self.base / ".codex").exists())
        self.assertNotIn("Retire", self.cli(*args, "--dry-run"))

    def test_install_preserves_conflicts_and_respects_agent_selection(self):
        home = self.base / "profile"
        env = {"HOME": str(home)}
        existing = home / ".agents/skills/taskspace"
        existing.mkdir(parents=True)
        (existing / "SKILL.md").write_text("mine")
        result = self.cli("install", env=env, ok=False)
        self.assertIn(str(existing), result)
        self.assertEqual((existing / "SKILL.md").read_text(), "mine")
        self.assertFalse((home / ".local").exists())
        self.assertFalse((home / ".claude").exists())
        self.cli("install", "--agent", "claude", env=env)
        self.assertTrue((home / ".claude/skills/taskspace").is_symlink())
        self.assertFalse((home / ".config").exists())

    def test_new_chat_chooses_a_checkout_and_remembers_it(self):
        repo = self.base / "backend"
        repo.mkdir()
        env = {"CODEX_THREAD_ID": "new-chat", "HOME": str(self.base)}
        args = ("join", "--new", "backend-retry", "Fix retries")
        subprocess.run(["git", "init", "-q", repo], check=True)
        subprocess.run(
            ["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.org",
             "-c", "commit.gpgsign=false", "commit", "-qm", "seed", "--allow-empty"],
            check=True,
        )
        preview = self.cli(*args, "--dry-run", env=env, cwd=repo)
        self.assertIn("new worktree from", preview)
        self.assertFalse((self.base / "Worktrees").exists())
        self.assertFalse((self.root.parent / "backend-retry").exists())
        out = self.cli(*args, env=env, cwd=repo)
        aid = out.split("assignment: ")[1].split()[0]
        path = Path(self.cli("cwd", env=env, cwd=self.base).strip())
        self.assertEqual(path.parent, self.base / "Worktrees")
        self.assertIn(f"Checkout: {path}", out)
        self.assertIn(str(path), self.cli("repos", env=env))
        self.assertTrue((path / ".git").is_file())
        self.assertFalse((self.base / "prompt").exists())
        self.cli("join", "--new", "duplicate", "Another task", env=env, cwd=repo, ok=False)
        self.assertFalse((self.root.parent / "duplicate").exists())
        self.cli("checkpoint", "Found retry cause", env=env)
        self.cli("leave", env=env)
        self.cli("cwd", env=env, cwd=self.base, ok=False)
        self.cli(*args, env=env, cwd=repo, ok=False)
        peer = {"CLAUDE_CODE_SESSION_ID": "next-chat", "HOME": str(self.base)}
        out = self.cli("-w", "backend-retry", "join", "--from", aid, env=peer, cwd=repo)
        self.assertIn("Found retry cause", out)
        self.assertEqual(Path(self.cli("cwd", env=peer).strip()), path)
        (repo / "draft").write_text("uncommitted")
        self.cli("join", "--new", "backend-draft", "Edit draft", env=env, cwd=repo)
        self.assertEqual(Path(self.cli("cwd", env=env).strip()), repo)
        self.assertEqual(list((self.base / "Worktrees").iterdir()), [path])

    def test_new_chat_in_place_without_a_commit(self):
        project = self.base / "project"
        project.mkdir()
        for i in (0, 1):
            if i:
                subprocess.run(["git", "init", "-q", project], check=True)
            env = {"OPENCODE_SESSION_ID": str(i), "HOME": str(self.base)}
            self.cli("join", "--new", f"project-{i}", "Start work", env=env, cwd=project)
            self.assertEqual(Path(self.cli("cwd", env=env).strip()), project)
        self.assertFalse((self.base / "Worktrees").exists())
        self.assertFalse((project / "state").exists())

    def test_cmux_safe_tab(self):
        prompt = "' ; touch injected ; echo $(something)\nline two"
        out = self.cli(
            "dispatch",
            "--agent",
            "codex",
            "--layout",
            "tab",
            "--wait",
            prompt,
            env={"CMUX_SURFACE_ID": "surface:1"},
        )
        self.assertIn(": checkpoint", out)
        self.assertIn("surface:38", out)
        self.assertIn(prompt, (self.base / "prompt").read_text())
        self.assertNotIn("injected", (self.base / "trace").read_text())
        self.assertFalse((self.root / "injected").exists())
        self.assertEqual(self.trace()[0][0], "new-surface")
        self.assertEqual(
            self.trace()[1],
            ["rename-tab", "--surface", "surface:38", self.trace()[1][-1]],
        )

    def test_cmux_split_and_probe(self):
        self.cli("probe", "--layout", "down", env={"CMUX_SURFACE_ID": "surface:3"})
        args = self.trace()[0]
        self.assertEqual(args[:4], ["new-split", "down", "--surface", "surface:3"])
        self.assertFalse((self.base / "prompt").exists())

    def test_herdr_split(self):
        out = self.cli(
            "dispatch",
            "--agent",
            "opencode",
            "--wait",
            "check refund",
            env={"HERDR_PANE_ID": "w1:p2", "CMUX_SURFACE_ID": "surface:1"},
        )
        self.assertIn("w1:p4", out)
        self.assertEqual(self.trace()[0][:3], ["pane", "split", "--current"])
        self.assertIn("--no-focus", self.trace()[0])
        self.assertIn("Review passed", self.cli("brief"))

    def test_herdr_tab(self):
        self.cli("probe", "--terminal", "herdr", "--layout", "tab")
        self.assertEqual(self.trace()[0][:2], ["tab", "create"])

    def test_fresh_agent_inherits_handoff(self):
        self.cli("start", "--agent", "claude", "Implement")
        self.cli("note", "Controller clears payment method.")
        self.cli("start", "--agent", "codex", "Validate")
        text = (self.base / "prompt").read_text()
        for item in (
            "Restore declined payments",
            "Review passed",
            "Controller clears payment method.",
            "Validate",
            "Report work so far",
        ):
            self.assertIn(item, text)
        self.assertNotIn("taskspace done", text)

    def test_open_chats_are_scoped_and_resume_without_a_worker(self):
        def ask(identity, *args, ok=True):
            return self.cli(*args, env=identity, cwd=self.base, ok=ok)

        first = {"CLAUDE_CODE_SESSION_ID": "one"}
        peer = {"OPENCODE_SESSION_ID": "ses_two"}
        fresh = {"CODEX_THREAD_ID": "three"}
        folder = self.base / "work"
        folder.mkdir()
        out = ask(first, "-w", "checkout", "join", "--cwd", str(folder), "Fix retry")
        aid = out.split("assignment: ")[1].split()[0]
        self.assertIn("Restore declined payments", out)
        self.assertIn(str(folder), ask(first, "status"))
        self.assertIn("Already", ask(first, "-w", "checkout", "join", ok=False))
        self.assertIn(
            "active", ask(peer, "-w", "checkout", "join", "--from", aid, ok=False)
        )
        ask(peer, "-w", "checkout", "join", "Review")
        ask(peer, "note", "token expires")
        self.assertIn("token expires", ask(first, "updates", "--peek"))
        self.assertIn("token expires", ask(first, "updates"))
        self.assertIn("No new", ask(first, "updates"))
        self.assertNotIn("token expires", ask(peer, "updates"))
        ask(first, "checkpoint", "Refresh in place", "--next", "Test second decline")
        ask(first, "blocked", "Need card")
        ask(first, "leave")
        ask(first, "status", ok=False)
        resumed = ask(fresh, "-w", "checkout", "join", "--from", aid)
        for item in ("Fix retry", str(folder), "Test second decline", "Need card"):
            self.assertIn(item, resumed)
        ask(fresh, "resume")
        ask(fresh, "checkpoint", "Second decline passes")
        self.assertIn("Second decline passes", ask(peer, "updates"))
        self.assertIn("Second decline passes", ask(peer, "show", aid))
        self.assertFalse((self.base / "prompt").exists())

    def test_idle_chat_can_renew_but_not_steal_work_back(self):
        old = {"OPENCODE_SESSION_ID": "ses_original"}
        new = {"OPENCODE_SESSION_ID": "ses_replacement"}
        self.cli("join", "Investigate", env=old)
        db = Space(self.root).db
        self.addCleanup(db.close)
        aid = db.execute("SELECT id FROM assignments").fetchone()[0]
        with db:
            db.execute("UPDATE sessions SET seen=0")
        self.cli("blocked", "Awaiting credentials", env=old)
        self.cli("join", "--from", aid, env=new, ok=False)
        with db:
            db.execute("UPDATE sessions SET seen=0")
        self.cli("join", "--from", aid, env=new)
        self.cli("checkpoint", "wrong owner", env=old, ok=False)
        self.cli("leave", env=old)
        self.cli("resume", env=new)
        self.assertNotIn("wrong owner", self.cli("log"))

    def test_explicit_prefix_for_harness_without_native_identity(self):
        out = self.cli("join", "--agent", "opencode", "Review")
        prefix = out.split("Command prefix for this chat: ")[1].splitlines()[0]
        env = dict(item.split("=", 1) for item in shlex.split(prefix)[:-1])
        self.cli("blocked", "not attached", ok=False)
        self.cli("checkpoint", "Verified retry", cwd=self.base, env=env)
        self.cli("leave", env=env)
        self.cli("note", "late", env=env, ok=False)
        self.assertIn("Verified retry", self.cli("tasks"))

    def test_joined_dispatch_and_visible_handoff(self):
        env = {"CLAUDE_CODE_SESSION_ID": "chat", "HERDR_PANE_ID": "w1:p1"}
        self.cli("join", "--cwd", str(self.base), "Investigate", env=env)
        self.cli("dispatch", "codex", "Trace logs", env=env)
        self.assertEqual(Path((self.base / "cwd").read_text()), self.base)
        self.assertIn("Review passed", self.cli("updates", env=env))
        self.cli("checkpoint", "Continue finding evidence", env=env)
        db = Space(self.root).db
        self.addCleanup(db.close)
        aid = db.execute("SELECT parent FROM sessions WHERE agent='codex'").fetchone()[
            0
        ]
        self.cli("leave", env=env)
        out = self.cli("dispatch", "codex", "--from", aid, "--wait", env=env)
        self.assertIn(": checkpoint", out)
        self.assertIn("Continue finding evidence", (self.base / "prompt").read_text())
        self.assertIn("Review passed", self.cli("show", aid))

    def test_progress_without_a_terminal_assignment_state(self):
        first = {"CLAUDE_CODE_SESSION_ID": "first"}
        second = {"CODEX_THREAD_ID": "second"}
        joined = self.cli("join", "Investigate retries", env=first)
        aid = joined.split("assignment: ")[1].split()[0]
        self.cli("checkpoint", "Found cause", "--next", "Test decline", env=first)
        self.cli("checkpoint", "Decline verified", env=first)
        self.cli("done", "obsolete command", env=first, ok=False)
        self.assertIn("running", self.cli("status", env=first))
        self.cli("leave", env=first)
        for view in (self.cli("tasks"), self.cli("brief"), self.cli("show", aid)):
            self.assertIn("Decline verified", view)
            self.assertNotIn("Test decline", view)
            self.assertNotIn("Recent completions", view)
            self.assertNotIn("Open assignments", view)
        self.assertIn("Found cause", self.cli("log"))
        self.assertIn("Decline verified", self.cli("join", "--from", aid, env=second))

    def test_previous_completion_is_a_resumable_checkpoint(self):
        space = Space(self.root)
        self.addCleanup(space.db.close)
        sid = space.register("review", None, "Review", "claude", "here", self.root)
        space.claim(sid)
        space.publish(sid, "checkpoint", "Earlier findings")
        with space.db:
            seq = space._event(sid, "done", "Verified the fix")
            space.db.execute(
                "UPDATE assignments SET progress='done',updated=? WHERE id=?", (seq, sid)
            )
        space.publish(sid, "closed", "exit")
        for view in (self.cli("tasks"), self.cli("brief"), self.cli("show", sid)):
            self.assertIn("checkpoint  Verified the fix", view)
            self.assertNotIn("Earlier findings", view)
        resumed = self.cli("join", "--agent", "codex", "--from", sid)
        self.assertIn("Verified the fix", resumed)
        self.assertEqual(space.assignment(sid)["progress"], "open")
        self.assertIn("Verified the fix", self.cli("log", "--id", str(seq)))

    def test_wait_uses_only_this_workers_reports(self):
        space = Space(self.root)
        self.addCleanup(space.db.close)
        first = space.register("test", None, "Review", "claude", "here", self.root)
        space.claim(first)
        space.publish(first, "checkpoint", "Reproduced issue")
        self.assertEqual(space.wait(first, 1), "checkpoint")
        space.publish(first, "blocked", "Need test data")
        space.publish(first, "checkpoint", "Documented the test setup")
        self.assertEqual(space.wait(first, 1), "blocked")
        space.publish(first, "closed", "exit")
        second = space.register(
            "test", None, "", "codex", "herdr", self.root, resume=first
        )
        with self.assertRaisesRegex(ValueError, "timed out"):
            space.wait(second, 0.01)
        space.claim(second)
        space.publish(second, "running", "Received data")
        space.publish(second, "checkpoint", "Test passed")
        self.assertEqual(space.wait(second, 1), "checkpoint")
        self.assertEqual(space.session(second)["state"], "running")
        space.publish(second, "failed", "Unexpected exit")
        self.assertEqual(space.wait(second, 1), "failed")

    def test_offline(self):
        self.assertIn(
            "offline",
            self.cli(
                "dispatch",
                "--terminal",
                "cmux",
                "Review",
                env={"FAIL": "yes"},
                ok=False,
            ),
        )
        self.assertIn("failed", self.cli("status"))

    def test_concurrency(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda i: self.cli("note", f"unique-{i}"), range(15)))
        self.assertEqual(self.cli("log").count("unique-"), 15)

    def test_unread(self):
        s = Space(self.root)
        self.addCleanup(s.db.close)
        p = s.register("main", None, "edit", "claude", "here", self.root)
        s.claim(p)
        s.publish("user", "note", "Shared decision")
        env = {"TASKSPACE_ROOT": str(self.root), "TASKSPACE_SESSION": p}
        self.assertIn("Shared decision", self.cli("updates", env=env))
        self.assertIn("No new", self.cli("updates", env=env))
        self.cli("dispatch", "--terminal", "herdr", "review", env=env)
        self.assertIn(p, self.cli("status"))
        child = s.db.execute("SELECT id FROM sessions WHERE parent=?", (p,)).fetchone()[
            0
        ]
        self.assertIn(
            "Recursive",
            self.cli(
                "dispatch",
                "--terminal",
                "herdr",
                "again",
                env={**env, "TASKSPACE_SESSION": child},
                ok=False,
            ),
        )
        self.assertIn("Review passed", self.cli("updates", env=env))

    def test_preview_batch(self):
        before = self.cli("log")
        for key in ("one", "two"):
            (self.base / f"{key}.txt").write_text("Investigate " + key)
        text = self.cli(
            "dispatch", "--terminal", "herdr", "--batch", str(self.base), "--dry-run"
        )
        self.assertIn("Investigate one", text)
        self.assertIn("Investigate two", text)
        self.assertFalse((self.base / "trace").exists())
        self.assertEqual(self.cli("log"), before)

    def test_worktrees(self):
        # Successful Git commands can print diagnostics alongside a checkout path.
        real_git = shlex.quote(shutil.which("git"))
        self.tool(
            "git",
            f'#!/bin/sh\necho "git: warning: test" >&2\nexec {real_git} "$@"\n',
        )
        repo = self.base / "local repository"
        repo.mkdir()

        def git(*args):
            subprocess.run(
                ["git", "-C", str(repo), *args], capture_output=True, check=True
            )

        git("init", "-q")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-m",
            "seed",
        )
        other = self.base / "frontend"
        subprocess.run(["git", "clone", "-q", str(repo), str(other)], check=True)
        self.cli("create", "payments", "--repo", str(repo), "--repo", str(other))
        self.assertIn(
            "Select a repository",
            self.cli("-w", "payments", "start", "codex", ok=False),
        )
        self.assertIn("frontend/worktrees/main", self.cli("-w", "payments", "repos"))
        self.cli(
            "-w",
            "payments",
            "dispatch",
            "codex",
            "--repo",
            repo.name,
            "--worktree",
            "--terminal",
            "cmux",
            "Fix",
        )
        cwd = Path((self.base / "cwd").read_text())
        self.assertEqual(
            cwd.parent,
            self.base / "spaces/payments/repositories/local repository/worktrees",
        )
        self.assertNotEqual(cwd.name, "main")
        self.assertIn("Review passed", self.cli("brief", cwd=cwd))
        self.assertEqual(list(repo.iterdir()), [repo / ".git"])

    def test_context_snapshot(self):
        folder = self.root / "context"
        self.cli("goal", "Revised user requirements")
        self.cli("checkpoint", "Waiting for response")
        brief = (folder / "BRIEF.md").read_text()
        self.assertIn("Revised user requirements", brief)
        self.assertIn("Waiting for response", brief)
        self.assertNotIn("Restore declined payments", brief)
        self.assertTrue((self.root / "state/state.sqlite3").is_file())
        self.assertIn("Waiting for response", (folder / "TASK.md").read_text())

    def test_final_git_snapshot_after_checkpoint(self):
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                self.root,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "seed",
                "--allow-empty",
            ],
            check=True,
        )
        self.tool(
            "codex",
            """#!/bin/sh
taskspace checkpoint 'Updated retry logic'
touch final.txt
""",
        )
        self.cli("start", "codex", "Edit")
        brief = self.cli("brief")
        for value in ("final.txt", "Updated retry logic", "closed", "checkpoint"):
            self.assertIn(value, brief)

    def test_codex_hooks_are_scoped_to_workspace_session(self):
        self.cli("install", "--agent", "codex")
        config = json.loads(self.cli("integration", "codex"))
        cmd = config["hooks"]["PostToolUse"][0]["hooks"][0]["command"]

        def hook(env, thread="test-codex"):
            return subprocess.check_output(
                ["/bin/sh", "-c", cmd], env=env, cwd=self.base, text=True,
                input=json.dumps({"session_id": thread, "hook_event_name": "PostToolUse"}),
            )

        self.assertEqual(hook(self.env), "")
        space = Space(self.root)
        self.addCleanup(space.db.close)
        sid = space.register("main", None, "test", "codex", "here", self.root)
        space.claim(sid)
        env = dict(self.env, TASKSPACE_ROOT=str(self.root), TASKSPACE_SESSION=sid)
        space.publish("user", "note", "cross-harness")
        response = json.loads(hook(env))["hookSpecificOutput"]
        self.assertEqual(response["hookEventName"], "PostToolUse")
        self.assertIn("cross-harness", response["additionalContext"])
        space.publish("user", "note", "original thread only")
        self.assertEqual(hook(env, "other-thread"), "")
        self.assertIn("original thread only", hook(env))
        self.assertEqual(hook(env), "")

    def test_native_hooks_scope_updates_to_the_joined_chat(self):
        self.cli("install", "--agent", "codex", "--agent", "claude")
        for agent, variable, after in [
            ("claude", "CLAUDE_CODE_SESSION_ID", "PostToolBatch"),
            ("codex", "CODEX_THREAD_ID", "PostToolUse"),
        ]:
            config = json.loads(self.cli("integration", agent))
            identity = {variable: "same-id"}

            def hook(event, thread="same-id", **extra):
                cmd = config["hooks"][event][0]["hooks"][0]["command"]
                payload = dict(
                    session_id=thread, hook_event_name=event, prompt="private prompt",
                    tool_response="private response", **extra,
                )
                return subprocess.check_output(
                    ["/bin/sh", "-c", cmd], env=self.env, cwd=self.base,
                    input=json.dumps(payload), text=True,
                )

            startup = hook("SessionStart", source="startup")
            self.assertIn("taskspace skill", startup)
            self.assertNotIn("Restore declined", startup)
            self.assertEqual(hook("UserPromptSubmit"), "")
            self.cli("join", "Trace decline", env=identity)
            self.cli("note", f"peer finding for {agent}")
            self.assertEqual(hook(after, thread="unrelated"), "")
            self.assertEqual(hook(after, agent_id="subagent"), "")
            self.assertEqual(hook("SessionStart", source="fork"), "")
            for source in ("compact", "resume"):
                brief = hook("SessionStart", source=source)
                self.assertIn("Restore declined", brief)
                self.assertIn("Trace decline", brief)
            report = json.loads(hook(after))["hookSpecificOutput"]
            self.assertEqual(report["hookEventName"], after)
            self.assertIn(f"peer finding for {agent}", report["additionalContext"])
            self.assertEqual(hook(after), "")
            self.cli("note", "new prompt finding")
            prompt = hook("UserPromptSubmit")
            self.assertIn(str(self.root), prompt)
            self.assertIn("new prompt finding", prompt)
            delivered = prompt + self.cli("log")
            self.assertNotIn("private prompt", delivered)
            self.assertNotIn("private response", delivered)
            self.cli("leave", env=identity)
            self.assertEqual(hook(after), "")

    def test_installer_merges_hooks_and_preserves_user_settings(self):
        home = self.base / "profile"
        codex, claude = home / "custom-codex", home / "custom-claude"
        env = {"HOME": str(home), "CODEX_HOME": str(codex), "CLAUDE_CONFIG_DIR": str(claude)}
        paths = (codex / "hooks.json", claude / "settings.json")
        existing = {"hooks": [{"type": "command", "command": "existing"}]}
        for path in paths:
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"hooks": {"SessionStart": [existing]}, "other": 42}))
        self.cli("install", env=env)
        before = [p.read_bytes() for p in paths]
        for path, after in zip(paths, ("PostToolUse", "PostToolBatch")):
            result = json.loads(path.read_text())
            command = result["hooks"][after][0]["hooks"][0]["command"]
            self.assertIn("$HOME/.local/bin/taskspace", command)
            self.assertNotIn(str(home), command)
            self.assertNotIn(str(CLI.parents[1]), command)
            self.assertEqual(result["other"], 42)
            self.assertEqual(result["hooks"]["SessionStart"][0], existing)
            self.assertEqual(len(result["hooks"]["SessionStart"]), 2)
            self.assertIn(after, result["hooks"])
            self.assertIn("UserPromptSubmit", result["hooks"])
        self.cli("install", env=env)
        self.assertEqual(before, [p.read_bytes() for p in paths])
        paths[1].write_text("malformed")
        self.assertIn(str(paths[1]), self.cli("install", env=env, ok=False))
        self.assertEqual(paths[1].read_text(), "malformed")
        self.cli("install", "--no-hooks", env=env)

    def test_portable_hook_upgrade_and_missing_install(self):
        path = self.base / ".claude/settings.json"
        path.parent.mkdir()
        original = shlex.join(["/old/python3.15", "-IB", str(CLI.parents[1] / "integrations/hook.py"), "claude"])
        old = {"type": "command", "timeout": 8, "command": original}
        path.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [old]}]}}))
        self.cli("install", "--agent", "claude", "--dry-run")
        self.assertEqual(json.loads(path.read_text())["hooks"]["SessionStart"][0]["hooks"], [old])
        self.cli("install", "--agent", "claude")
        groups = json.loads(path.read_text())["hooks"]["SessionStart"]
        self.assertEqual(len(groups), 1)
        command = groups[0]["hooks"][0]["command"]
        self.assertIn("$HOME/.local/bin/taskspace", command)
        self.assertEqual(groups[0]["hooks"][0]["timeout"], 8)
        event = json.dumps({"hook_event_name": "SessionStart", "session_id": "test"})

        def run(home):
            return subprocess.check_output(
                ["/bin/sh", "-c", command], input=event, text=True,
                env={**self.env, "HOME": str(home)}, cwd=self.base,
            )
        self.assertIn("taskspace skill", run(self.base))
        self.assertEqual(run(self.base / "empty-home"), "")
        (self.base / ".claude/skills/taskspace").unlink()
        self.assertEqual(run(self.base), "")

    def test_custom_portable_hook_is_not_duplicated(self):
        path = self.base / ".codex/hooks.json"
        path.parent.mkdir()
        custom = {"type": "command", "command": '"$HOME/.local/bin/taskspace" _hook codex'}
        original = json.dumps({"hooks": {"SessionStart": [{"hooks": [custom]}]}})
        path.write_text(original)
        self.assertIn("Conflicting Taskspace hook", self.cli("install", "--agent", "codex", ok=False))
        self.assertEqual(path.read_text(), original)
        self.assertFalse((self.base / ".local/bin/taskspace").is_symlink())

    def test_failed_render_does_not_lose_a_committed_write(self):
        path = self.root / "context/BRIEF.md"
        path.unlink()
        path.mkdir()
        self.cli("note", "preserved")
        self.assertEqual(self.cli("log").count("preserved"), 1)
        path.rmdir()
        self.cli("brief")
        self.assertIn("preserved", path.read_text())

    def test_decision_conflicts_and_stale_writers(self):
        one = self.cli("decision", "--topic", "expiry", "First").strip().split("#")[-1]
        two = self.cli("decision", "--topic", "expiry", "Second").strip().split("#")[-1]
        self.assertIn("CONFLICT: expiry", self.cli("brief"))
        self.cli(
            "decision",
            "--topic",
            "expiry",
            "--supersedes",
            one,
            "--supersedes",
            two,
            "Resolved",
        )
        self.cli("decision", "--supersedes", one, "Stale", ok=False)
        current = (self.root / "context/DECISIONS.md").read_text()
        self.assertNotIn("First", current)
        self.assertNotIn("CONFLICT", current)
        self.assertIn("Resolved", current)
        self.assertNotIn("Stale", self.cli("log"))
        self.assertIn("First", self.cli("log", "--id", one))

    def test_restart_with_different_harness_after_noisy_history(self):
        space = Space(self.root)
        self.addCleanup(space.db.close)
        cwd = self.root / "backend"
        cwd.mkdir()
        task = "Start here " + "a" * 800 + " ORIGINAL-MIDDLE " + "b" * 800
        sid = space.register("review", None, task, "claude", "here", cwd)
        space.claim(sid)
        self.cli("start", "codex", "--from", sid, ok=False)
        space.publish(sid, "blocked", "obsolete blocker")
        space.publish(sid, "running", "unblocked")
        self.cli(
            "checkpoint",
            "--session",
            sid,
            "done so far " + "x" * 1800,
            "--next",
            "test the decline",
        )
        space.publish(sid, "decision", "Never capture twice")
        space.publish(sid, "closed", "exit")
        self.cli("resume", "--session", sid, ok=False)
        for i in range(105):
            space.publish("user", "note", f"noise {i}")
        self.assertIn("ORIGINAL-MIDDLE", self.cli("show", sid))
        self.cli("start", "codex", "--from", sid)
        prompt = (self.base / "prompt").read_text()
        self.assertIn(task, prompt)
        self.assertIn("test the decline", prompt)
        self.assertIn("Never capture twice", prompt)
        self.assertNotIn("obsolete blocker", prompt)
        self.assertNotIn("noise 12", prompt)
        self.assertEqual(Path((self.base / "cwd").read_text()), cwd)
        self.assertEqual(space.assignment(sid)["progress"], "open")
        self.assertNotEqual(space.assignment(sid)["owner"], sid)

    def test_paged_hook_delivery_and_interrupted_output(self):
        space = Space(self.root)
        self.addCleanup(space.db.close)
        sid = space.register("main", None, "test", "claude", "here", self.root)
        env = {"TASKSPACE_ROOT": str(self.root), "TASKSPACE_SESSION": sid}
        space.publish("user", "note", "during launch")
        space.claim(sid)
        for i in range(14):
            space.publish("user", "note", f"payload-{i}.")
        space.publish("user", "note", "large" + "Z" * 7000 + "tail")
        with self.assertRaises(BrokenPipeError), space.updates(sid):
            raise BrokenPipeError
        self.assertIn("during launch", self.cli("updates", "--peek", env=env))
        pages = []
        for _ in range(6):
            raw = self.cli("_hook", "PostToolBatch", env=env)
            if not raw:
                break
            hook = json.loads(raw)["hookSpecificOutput"]
            self.assertEqual(hook["hookEventName"], "PostToolBatch")
            pages.append(hook["additionalContext"])
        self.assertIn("during launch", pages[0])
        self.assertGreaterEqual(len(pages), 3)
        combined = "".join(pages)
        self.assertEqual(combined.count("Z"), 7000)
        self.assertIn("tail", combined)
        for i in range(14):
            self.assertEqual(combined.count(f"payload-{i}."), 1)
        self.assertIn("No new", self.cli("updates", env=env))

    def test_legacy_migration_keeps_history_and_checkout(self):
        old = self.base / "old"
        meta = old / ".ats"
        meta.mkdir(parents=True)
        (meta / "CONTEXT.md").write_text("Legacy objective")
        db = sqlite3.connect(meta / "state.sqlite3")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE sessions(id TEXT PRIMARY KEY,name TEXT,parent TEXT,task TEXT,agent TEXT,
              terminal TEXT,cwd TEXT,state TEXT,seen INTEGER,target TEXT DEFAULT '',
              snapshot TEXT DEFAULT '',cursor INTEGER DEFAULT 0);
            CREATE TABLE events(seq INTEGER PRIMARY KEY,ts INTEGER,sid TEXT,kind TEXT,message TEXT);
            INSERT INTO events VALUES(1,100,'original','checkpoint','Legacy next action');
        """)
        with db:
            db.execute(
                """INSERT INTO sessions(id,name,task,agent,terminal,cwd,state,seen)
                VALUES('original','old','Legacy work','claude','here',?,'closed',100)""",
                (str(old),),
            )
            db.execute(
                """INSERT INTO sessions(id,name,task,agent,terminal,cwd,state,seen)
                VALUES('review','old','Legacy review','claude','here',?,'done',101)""",
                (str(old),),
            )
            db.execute("INSERT INTO events VALUES(2,101,'review','done','Reviewed retry')")
        self.assertIn("Legacy next action", self.cli("brief", cwd=old))
        self.assertIn("checkpoint  Reviewed retry", self.cli("show", "review", cwd=old))
        self.assertIn("Reviewed retry", self.cli("join", "--agent", "codex", "--from", "review", cwd=old))
        self.cli("start", "codex", "--from", "original", cwd=old)
        self.assertIn("Legacy objective", (self.base / "prompt").read_text())
        self.assertEqual(self.cli("log", cwd=old).count("Legacy next action"), 1)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_manual_retry(self):
        self.cli("start", "--agent", "claude", "Main task")
        self.cli("start", "--agent", "opencode", "Check tests")
        self.assertIn("New insight", (self.base / "prompt").read_text())

    def test_bad_inputs(self):
        self.cli("create", "../escape", ok=False)
        self.cli(
            "dispatch", "--name", "bad;run", "--terminal", "herdr", "test", ok=False
        )
        self.cli("dispatch", "--terminal", "bogus", "test", ok=False)
        self.cli("dispatch", "--terminal", "cmux", "", ok=False)
        self.assertFalse((self.base / "trace").exists())
