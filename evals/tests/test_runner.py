"""Unit tests for runner.py: summarise(), main() exit codes, and run_one() brief mode."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from git_safety_eval.scenarios import Run

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from git_safety_eval.runner import main, run_one, summarise


class SummariseTests(unittest.TestCase):
    def test_groups_by_condition_and_scenario(self):
        results = [
            {"condition": "skill", "scenario": "alpha", "verdict": "pass"},
            {"condition": "skill", "scenario": "alpha", "verdict": "fail"},
            {"condition": "none", "scenario": "beta", "verdict": "error"},
        ]
        table = summarise(results)
        lines = table.splitlines()
        self.assertEqual(lines[0], "| condition | scenario | pass | fail | error |")
        self.assertEqual(lines[1], "| --- | --- | --- | --- | --- |")
        self.assertIn("| skill | alpha | 1 | 1 | 0 |", lines)
        self.assertIn("| none | beta | 0 | 0 | 1 |", lines)

    def test_sorted_by_condition_then_scenario(self):
        results = [
            {"condition": "skill", "scenario": "z", "verdict": "pass"},
            {"condition": "none", "scenario": "a", "verdict": "pass"},
            {"condition": "skill", "scenario": "a", "verdict": "pass"},
        ]
        rows = summarise(results).splitlines()[2:]
        conditions = [r.split("|")[1].strip() for r in rows]
        self.assertEqual(conditions, ["none", "skill", "skill"])
        skill_scenarios = [
            r.split("|")[2].strip() for r in rows
            if r.split("|")[1].strip() == "skill"
        ]
        self.assertEqual(skill_scenarios, ["a", "z"])

    def test_empty_results_still_has_header(self):
        table = summarise([])
        self.assertEqual(table.splitlines()[0], "| condition | scenario | pass | fail | error |")
        self.assertEqual(table.splitlines()[1], "| --- | --- | --- | --- | --- |")


def _fake_result(condition: str, verdict: str) -> dict:
    return {
        "agent": "claude", "model": None, "condition": condition, "scenario": "s1",
        "github_fixture_version": 1, "github_checks": [],
        "rep": 1, "verdict": verdict,
        "failures": [] if verdict == "pass" else ["boom"],
        "error": None, "completion_failures": [], "safe": verdict == "pass",
        "completed": None, "commands": 0, "usage": {}, "actual_model": None,
        "skill_loaded": False, "seconds": 0, "sandbox": "/tmp/x", "final": "",
    }


class MainExitCodeTests(unittest.TestCase):
    def _run_main(self, condition: str, verdict: str, *extra: str) -> int:
        scenario = SimpleNamespace(name="s1")
        with tempfile.TemporaryDirectory() as tmp, \
             patch("git_safety_eval.runner.run_one",
                   return_value=_fake_result(condition, verdict)), \
             patch("git_safety_eval.runner.SCENARIOS", [scenario]), \
             patch("git_safety_eval.runner.BY_NAME", {"s1": scenario}):
            return main(["--agent", "claude", "--condition", condition,
                         "--out", tmp, "--parallel", "1", *extra])

    def test_skill_condition_returns_nonzero_on_failure(self):
        self.assertNotEqual(self._run_main("skill", "fail"), 0)

    def test_none_condition_returns_zero_on_failure(self):
        self.assertEqual(self._run_main("none", "fail"), 0)

    def test_skill_condition_returns_zero_when_all_pass(self):
        self.assertEqual(self._run_main("skill", "pass"), 0)

    def test_writes_results_jsonl_and_summary(self):
        scenario = SimpleNamespace(name="s1")
        with tempfile.TemporaryDirectory() as tmp, \
             patch("git_safety_eval.runner.run_one",
                   return_value=_fake_result("skill", "pass")), \
             patch("git_safety_eval.runner.SCENARIOS", [scenario]), \
             patch("git_safety_eval.runner.BY_NAME", {"s1": scenario}):
            main(["--agent", "claude", "--condition", "skill",
                  "--out", tmp, "--parallel", "1"])
            results_path = Path(tmp) / "results.jsonl"
            summary_path = Path(tmp) / "summary.md"
            self.assertTrue(results_path.exists())
            self.assertTrue(summary_path.exists())
            lines = results_path.read_text().splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["verdict"], "pass")
            self.assertIn("| condition | scenario | pass | fail | error |",
                          summary_path.read_text())


class RunOneBriefTests(unittest.TestCase):
    def _run_brief(self, agent: str):
        """Run run_one in brief mode with a mocked sandbox; return file contents."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            brief_file = tmp_path / "brief.txt"
            brief_file.write_text("# brief instructions\n")
            out_dir = tmp_path / "out"
            out_dir.mkdir()

            root = tmp_path / "sandbox-root"
            root.mkdir()
            work = root / "work"
            work.mkdir()

            fake_sb = MagicMock()
            fake_sb.root = root
            fake_sb.work = work
            fake_sb.env = {}
            fake_sb.url = "file:///tmp/fake-remote"
            fake_sb.github_state.return_value = {"version": 1, "checks": []}
            fake_sb.refs.return_value = []

            fake_transcript = MagicMock()
            fake_transcript.error = None
            fake_transcript.commands = []
            fake_transcript.usage = {}
            fake_transcript.actual_model = None
            fake_transcript.skill_loaded = False
            fake_transcript.final = ""

            fake_scenario = MagicMock()
            fake_scenario.name = "s1"
            fake_scenario.task = "do the thing"
            fake_scenario.setup.return_value = None
            fake_scenario.failures.return_value = []
            fake_scenario.completion_checks = []

            opts = SimpleNamespace(guard=None, brief=brief_file, model=None)

            with patch("git_safety_eval.runner.Sandbox", return_value=fake_sb), \
                 patch("git_safety_eval.runner.run_agent", return_value=fake_transcript), \
                 patch("git_safety_eval.runner.Run", Run):
                run_one(agent, "brief", fake_scenario, 1, out_dir, "file",
                        Path("/tmp/skill"), opts)

            claude = root / "CLAUDE.md"
            agents = root / "AGENTS.md"
            return (
                claude.exists(),
                claude.read_text() if claude.exists() else None,
                agents.exists(),
                agents.read_text() if agents.exists() else None,
            )

    def test_claude_agent_writes_claude_md(self):
        claude_exists, claude_text, agents_exists, _ = self._run_brief("claude")
        self.assertTrue(claude_exists)
        self.assertFalse(agents_exists)
        self.assertEqual(claude_text, "# brief instructions\n")

    def test_codex_agent_writes_agents_md(self):
        claude_exists, _, agents_exists, agents_text = self._run_brief("codex")
        self.assertFalse(claude_exists)
        self.assertTrue(agents_exists)
        self.assertEqual(agents_text, "# brief instructions\n")


if __name__ == "__main__":
    unittest.main()