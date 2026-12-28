"""Exercise the installed launcher against local Git history. No network or live profiles."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from taskspace.upgrade import BASE, REPO


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="taskspace upgrade ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.source = self.home / "upstream"
        self.clone = self.home / "installed"
        self.cli = self.home / ".local/bin/taskspace"
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", PYTHONDONTWRITEBYTECODE="1")
        self.source.mkdir()
        for folder in ("taskspace", "bin", "skills", "integrations"):
            shutil.copytree(BASE / folder, self.source / folder, ignore=shutil.ignore_patterns("__pycache__"))
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Tests")
        self.git("config", "user.email", "test@example.invalid")
        self.release("0.2.0")
        self.git("clone", str(self.source), str(self.clone))
        url = f"https://{REPO}.git"
        self.git("remote", "set-url", "origin", url, cwd=self.clone)
        self.git("config", f"url.{self.source.as_uri()}.insteadOf", url, cwd=self.clone)
        self.run_cli("install", "--agent", "codex", "--no-hooks", launcher=self.clone / "bin/taskspace")

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.source, env=self.env,
                                       stderr=subprocess.PIPE, text=True).strip()

    def release(self, version, *, tag=None):
        (self.source / "taskspace/__init__.py").write_text(f'__version__ = "{version}"\n')
        self.git("add", ".")
        self.git("commit", "-m", version)
        self.git("tag", "-a", tag or f"v{version}", "-m", version)

    def run_cli(self, *args, launcher=None, ok=True):
        proc = subprocess.run([launcher or self.cli, *args], cwd=self.home, env=self.env,
                              text=True, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)
        return proc.stdout + proc.stderr

    def test_stable_upgrade_preserves_scope_and_runs_updated_installer(self):
        self.run_cli("install", "--agent", "claude")
        hook = self.home / ".claude/settings.json"
        settings = hook.read_bytes()
        skill = self.home / ".agents/skills/taskspace-dispatch"
        skill.unlink()
        before = self.git("rev-parse", "HEAD", cwd=self.clone)
        self.release("0.9.0")
        with (self.source / "taskspace/install.py").open("a") as file:
            file.write('\nprint("new installer loaded")\n')
        self.release("0.10.0")
        self.release("1.0.0-rc.1")
        self.git("tag", "v02.0.0")
        self.assertIn("Latest stable: v0.10.0", self.run_cli("version"))
        self.assertIn("Preview only", self.run_cli("upgrade", "--dry-run"))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), before)
        self.assertFalse(skill.exists())
        result = self.run_cli("upgrade")
        self.assertIn("new installer loaded", result)
        self.assertIn("Upgraded Taskspace to v0.10.0", result)
        self.assertTrue(skill.is_symlink())
        self.assertEqual(hook.read_bytes(), settings)
        self.assertFalse((self.home / ".codex").exists())
        self.assertFalse((self.home / ".config/opencode").exists())
        self.assertEqual(self.run_cli("--version").strip(), "agent-taskspace 0.10.0")
        self.assertIn("Already up to date", self.run_cli("upgrade"))
        self.assertFalse((self.home / "Workspaces").exists())

    def test_wrong_origin_dirty_tree_and_detached_head(self):
        self.release("0.3.0")
        local = self.clone / "scratch"
        local.write_text("do not touch")
        self.assertIn("Local changes", self.run_cli("upgrade", ok=False))
        self.assertEqual(local.read_text(), "do not touch")
        local.unlink()
        self.git("checkout", "--detach", cwd=self.clone)
        self.assertIn("main branch", self.run_cli("upgrade", ok=False))
        self.git("checkout", "main", cwd=self.clone)
        self.git("remote", "set-url", "origin", str(self.home), cwd=self.clone)
        self.assertIn("Expected Taskspace origin", self.run_cli("upgrade", ok=False))
        self.assertIn("Installed: v0.2.0", self.run_cli("version", ok=False))
        self.assertIn("0.2.0", self.run_cli("--version"))

    def test_divergence_and_mismatched_tags_do_not_move_head(self):
        self.release("0.3.0", tag="v0.4.0")
        self.assertIn("does not match", self.run_cli("upgrade", ok=False))
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-m", "local only", cwd=self.clone)
        before = self.git("rev-parse", "HEAD", cwd=self.clone)
        self.assertIn("fast-forward", self.run_cli("upgrade", ok=False))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), before)

    def test_existing_conflict_prevents_checkout_update(self):
        self.release("0.3.0")
        path = self.home / ".agents/skills/taskspace-checkpoint"
        path.unlink()
        path.mkdir()
        self.assertIn("blocked by existing paths", self.run_cli("upgrade", ok=False))
        self.assertIn("0.2.0", self.run_cli("--version"))
        self.assertTrue(path.is_dir())

    def test_off_main_release_does_not_move_head(self):
        self.git("checkout", "-b", "experimental")
        self.release("0.4.0")
        self.assertIn("belong to origin/main", self.run_cli("upgrade", ok=False))
        self.assertIn("0.2.0", self.run_cli("--version"))

    def test_post_upgrade_error_reports_partial_installation(self):
        with (self.source / "taskspace/install.py").open("a") as file:
            file.write('\nraise ValueError("simulated installer error")\n')
        self.release("0.4.0")
        result = self.run_cli("upgrade", ok=False)
        self.assertIn("Checkout advanced to v0.4.0", result)
        self.assertIn("install --refresh", result)
        self.assertNotIn("Upgraded Taskspace", result)
        self.assertIn("0.4.0", self.run_cli("--version"))
