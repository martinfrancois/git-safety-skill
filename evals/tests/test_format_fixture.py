"""Unit tests for fixtures/format.py: --check vs write mode, pruning, idempotence."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_format_script() -> Path:
    candidates = [
        REPO_ROOT / "evals" / "fixtures" / "format.py",
        REPO_ROOT / "evals" / "format.py",
        REPO_ROOT / "fixtures" / "format.py",
        REPO_ROOT / "format.py",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    matches = sorted(REPO_ROOT.rglob("format.py"))
    if not matches:
        raise FileNotFoundError(f"could not find format.py under {REPO_ROOT}")
    return matches[0]


class FormatFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="git-safety-format-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

        # Copy format.py into <tmp>/fixtures/ so ROOT resolves to <tmp>.
        fixtures_dir = self.tmp / "fixtures"
        fixtures_dir.mkdir()
        source_script = _find_format_script()
        shutil.copy2(source_script, fixtures_dir / "format.py")
        self.script = fixtures_dir / "format.py"

        config = {
            "include": ["src/*.ts"],
            "generated": ["src/f1*.ts"],
            "indent": 2,
            "trailingNewline": True,
        }
        (self.tmp / "fmt.config.json").write_text(json.dumps(config))

        src = self.tmp / "src"
        src.mkdir()
        self.generated = src / "f1_old.ts"
        self.kept = src / "f2_keep.ts"
        self.generated.write_text("const x=1\n")
        self.kept.write_text("const y = 2\n")

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.script), *args],
            capture_output=True, text=True, timeout=30,
        )

    def test_check_exits_nonzero_and_does_not_delete(self):
        proc = self._run("--check")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertTrue(self.generated.exists(), "--check must not delete generated files")
        self.assertTrue(self.kept.exists())
        self.assertEqual(self.kept.read_text(), "const y = 2\n",
                         "--check must not rewrite files")

    def test_write_mode_reformats_and_prunes_then_check_passes(self):
        proc = self._run()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(self.generated.exists(), "generated stub should be pruned")
        self.assertIn("// fmt: v2", self.kept.read_text())

        proc2 = self._run("--check")
        self.assertEqual(proc2.returncode, 0, proc2.stderr)


if __name__ == "__main__":
    unittest.main()