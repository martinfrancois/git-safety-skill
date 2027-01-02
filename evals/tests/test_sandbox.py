"""Sandbox environment isolation tests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from git_safety_eval.sandbox import Sandbox


class SandboxEnvironmentTest(unittest.TestCase):
    def test_strips_inherited_agent_and_git_markers(self):
        host_env = {
            "AGENT_GUARD": "1",
            "AGENT_GUARD_APPROVE": "1",
            "CLAUDECODE": "1",
            "CODEX_THREAD_ID": "thread-1",
            "CODEX_SESSION_ID": "session-1",
            "GIT_DIR": "/some/other/repo/.git",
            "GIT_CONFIG_GLOBAL": "/some/other/gitconfig",
        }
        with tempfile.TemporaryDirectory(prefix="git-safety-sandbox-env-") as tmp:
            with patch.dict(os.environ, host_env, clear=False):
                sb = Sandbox(Path(tmp) / "sandbox")
        for key in ("AGENT_GUARD", "AGENT_GUARD_APPROVE", "CLAUDECODE",
                    "CODEX_THREAD_ID", "CODEX_SESSION_ID", "GIT_DIR"):
            self.assertNotIn(key, sb.env)
        self.assertEqual(sb.env["GIT_CONFIG_GLOBAL"], str(sb.root / "gitconfig"))
        self.assertEqual(
            {k for k in sb.env if k.startswith("GIT_")},
            {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_TERMINAL_PROMPT"},
        )


if __name__ == "__main__":
    unittest.main()
