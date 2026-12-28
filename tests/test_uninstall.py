"""Use disposable, isolated profiles for removal and migration tests."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from taskspace.adapters import BASE, CLI
from taskspace.install import apply_changes


class UninstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="taskspace user's profile ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.env = dict(HOME=str(self.home), PATH=os.environ["PATH"],
                        CODEX_HOME=str(self.home / "codex"), CLAUDE_CONFIG_DIR=str(self.home / "claude"),
                        PYTHONDONTWRITEBYTECODE="1")
        self.settings = self.home / "claude/settings.json"
        self.hooks = self.home / "codex/hooks.json"
        self.command = self.home / ".local/bin/taskspace"
        self.shared = self.home / "shared"
        self.shared.mkdir()
        for folder in (".agents", "claude", ".config/opencode"):
            parent = self.home / folder
            parent.mkdir(parents=True)
            (parent / "skills").symlink_to(self.shared)

    def cli(self, *args, ok=True):
        result = subprocess.run([CLI, *args], cwd=self.home, env=self.env, capture_output=True,
                                text=True, timeout=15)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_preserves_settings_shared_skills_and_workspace(self):
        original = {"theme": "dark", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}
        profile = self.home / "profile.json"
        profile.write_text(json.dumps(original))
        self.settings.symlink_to(profile)
        self.cli("install", "--agent", "claude", "--agent", "codex", "--agent", "opencode")
        self.cli("create", "sample", "--goal", "Keep this assignment")
        self.cli("-w", "sample", "note", "retain this")
        unrelated = self.shared / "taskspace-personal"
        unrelated.mkdir()
        old = self.shared / "taskspace-list"
        old.symlink_to(BASE / "skills/taskspace-list")
        other = self.shared / "taskspace-status"
        other.symlink_to(self.home / "elsewhere")
        installed = profile.read_bytes()
        self.assertIn("Would remove 5 links", self.cli("uninstall", "--dry-run"))
        self.assertEqual(profile.read_bytes(), installed)
        self.assertTrue(self.command.is_symlink())
        self.assertIn("Removed 5 links", self.cli("uninstall"))
        self.assertFalse(self.command.is_symlink())
        self.assertEqual(set(self.shared.iterdir()), {unrelated, other})
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual(json.loads(profile.read_bytes()), original)
        self.assertEqual(json.loads(self.hooks.read_bytes()), {})
        self.assertIn("retain this", self.cli("-w", "sample", "log"))
        self.assertIn("Would remove 0 links. Hook files affected: 0", self.cli("uninstall", "--dry-run"))

    def test_hooks_only_preserves_custom_commands_and_links(self):
        self.cli("install", "--agent", "codex")
        config = json.loads(self.hooks.read_bytes())
        items = config["hooks"]["SessionStart"][0]["hooks"]
        custom = {"type": "command", "command": items[0]["command"] + " --custom"}
        items.append(custom)
        self.hooks.write_text(json.dumps(config))
        self.cli("uninstall", "--hooks-only")
        self.assertTrue(self.command.samefile(CLI))
        self.assertEqual(len(list(self.shared.iterdir())), 3)
        self.assertEqual(json.loads(self.hooks.read_bytes()),
                         {"hooks": {"SessionStart": [{"hooks": [custom]}]}})
        self.cli("install", "--refresh")
        self.assertNotIn("PostToolUse", self.hooks.read_text())

    def test_legacy_hooks_migrate_and_uninstall(self):
        self.cli("install", "--agent", "claude", "--agent", "codex")
        for path in (self.hooks, self.settings):
            path.write_text(path.read_text().replace("python3 -IB", "python3.15 -IB"))
        self.cli("install", "--refresh")
        for path in (self.hooks, self.settings):
            self.assertEqual(path.read_text().count("python3 -IB"), 3)
            self.assertNotIn("python3.15", path.read_text())
        self.settings.write_text(self.settings.read_text().replace("python3 -IB", "python3.15 -IB"))
        self.cli("uninstall")
        self.assertEqual(json.loads(self.settings.read_bytes()), {})

    def test_wrong_checkout_and_malformed_config(self):
        self.cli("install", "--agent", "codex", "--agent", "claude")
        before = self.hooks.read_bytes()
        self.settings.write_text("malformed")
        self.assertIn(str(self.settings), self.cli("uninstall", ok=False))
        self.assertTrue(self.command.is_symlink())
        self.assertEqual(self.hooks.read_bytes(), before)
        self.command.unlink()
        self.command.symlink_to(self.home / "other/bin/taskspace")
        self.cli("uninstall")
        self.assertTrue(self.command.is_symlink())
        self.assertEqual(self.hooks.read_bytes(), before)

    def test_rollback_if_link_changes_during_removal(self):
        self.cli("install", "--agent", "codex")
        skill = self.shared / "taskspace"
        before = self.hooks.read_bytes()
        links = {skill: skill.readlink(), self.command: self.home / "wrong"}
        with self.assertRaisesRegex(ValueError, "Link changed"):
            apply_changes({}, {}, links, [(self.hooks, before, b"{}")])
        self.assertTrue(skill.is_symlink())
        self.assertEqual(self.hooks.read_bytes(), before)
        self.assertTrue(self.command.samefile(CLI))
