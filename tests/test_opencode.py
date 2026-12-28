"""Opt-in smoke test: real OpenCode V2 with a loopback-only fake model."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from taskspace.adapters import CLI
from taskspace.store import Space


@unittest.skipUnless(os.getenv("TASKSPACE_TEST_OPENCODE"), "requires OpenCode V2")
class OpenCodeIntegration(unittest.TestCase):
    def test_plugin_delivers_only_to_bound_session(self):
        binary = shutil.which(os.getenv("TASKSPACE_TEST_OPENCODE", "opencode-v2"))
        self.assertIsNotNone(binary)
        requests = []

        class Model(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                request = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append(request)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(
                    b'data: {"id":"test","object":"chat.completion.chunk","created":1,"model":"stub",'
                    b'"choices":[{"index":0,"delta":{"role":"assistant","content":"ok"},"finish_reason":"stop"}]}\n\n'
                    b"data: [DONE]\n\n"
                )

        server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        root = home / "workspace"
        space = Space(root, create=True)
        self.addCleanup(space.db.close)
        sid = space.register("test", None, "test", "opencode-v2", "here", root)
        space.claim(sid)
        space.publish("user", "note", "UNIQUE-PEER-FINDING")
        env = {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / "config"),
            "XDG_DATA_HOME": str(home / "data"),
            "XDG_STATE_HOME": str(home / "state"),
            "XDG_CACHE_HOME": str(home / "cache"),
            "PATH": os.environ["PATH"],
            "TASKSPACE_ROOT": str(root),
            "TASKSPACE_SESSION": sid,
            "TASKSPACE_CLI": str(CLI),
            "STUB_API_KEY": "unused",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        config = json.loads(
            subprocess.check_output([CLI, "integration", "opencode-v2"], env=env)
        )
        config["model"] = "localtest/stub"
        config["providers"] = {
            "localtest": {
                "name": "Test",
                "env": ["STUB_API_KEY"],
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": f"http://127.0.0.1:{server.server_port}/v1"},
                "models": {"stub": {"name": "Stub"}},
            }
        }
        folder = home / "config/opencode"
        folder.mkdir(parents=True)
        (folder / "opencode.json").write_text(json.dumps(config))
        for session, expected in [
            ("ses_unrelated", False),
            (f"ses_taskspace_{sid}", True),
        ]:
            requests.clear()
            result = subprocess.run(
                [
                    binary,
                    "run",
                    "--standalone",
                    "--model",
                    "localtest/stub",
                    "--session",
                    session,
                    "--title",
                    "Smoke test",
                    "Reply ok",
                ],
                check=False,
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            self.assertTrue(requests, result.stderr[-500:])
            self.assertEqual(
                any(b"UNIQUE-PEER-FINDING" in r for r in requests), expected
            )
