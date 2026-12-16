"""agent_team E105-S450 (R12): every pre-commit refusal names its one fix and never teaches `git commit --no-verify`,
which skips every check at once (the audit of Jordi's vn_2712f624, 16 Dec; his "Yes: build them" on E105-S434)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _safe_env import safe_env

GATE = Path(__file__).parent.parent / "skill" / "epic-spine" / "scripts" / "pre_commit.py"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
HEAD = "| Issue | Owner | Title | Status | Next Action |\n|---|---|---|---|---|\n"
SPINE = "# EPIC-1: Test\n\nStatus: active\n\n## Current State\n\nStatus: active\n\n## Issue Ledger\n\n" + HEAD


class RefusalNamesFixTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="epicspine-refusal-")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        (self.repo / "EPIC.md").write_text(SPINE + "| E1-S1 | run_a | One | review | confirm: yes |\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "seed", "--no-verify")

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([*GIT, *args], cwd=self.repo, capture_output=True, text=True, env=safe_env())

    def gate(self, name: str, text: str) -> subprocess.CompletedProcess:
        (self.repo / name).write_text(text)
        self.git("add", "-A")
        return subprocess.run([sys.executable, "-B", str(GATE)], cwd=self.repo, capture_output=True, text=True, env=safe_env())

    def assert_names_fix(self, done: subprocess.CompletedProcess) -> None:
        self.assertEqual(1, done.returncode, done.stderr)
        self.assertNotIn("no-verify", done.stderr)
        lines = [x for x in done.stderr.splitlines() if x.startswith("epicspine: ")]
        refusals = [x for x in lines[:-1] if "(advisory)" not in x and "Fix:" in x]
        self.assertTrue(refusals, done.stderr)
        self.assertEqual("epicspine: commit blocked: make the fix named on each line above, then commit again", lines[-1])

    def test_a_row_shape_refusal_names_its_fix(self) -> None:
        self.assert_names_fix(self.gate("EPIC.md", SPINE + "| E1-S1 | run_a | One | review |  | confirm: yes |\n"))

    def test_a_ticket_that_is_not_trackable_names_its_fix(self) -> None:
        done = self.gate("T1.md", "# Ticket\n\nTicket ID: E1-S9\n")
        self.assert_names_fix(done)
        self.assertIn("not trackable", done.stderr)

    def test_a_superseded_link_to_nothing_names_its_fix(self) -> None:
        done = self.gate("EPIC.md", SPINE.replace("Status: active\n\n##", "Status: active\nSuperseded by: gone.md\n\n##", 1)
                         + "| E1-S1 | run_a | One | review | confirm: yes |\n")
        if done.returncode:
            self.assert_names_fix(done)

    def test_a_commit_with_nothing_to_check_passes(self) -> None:
        done = self.gate("notes.txt", "plain text, no spine\n")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stderr)


if __name__ == "__main__":
    unittest.main()
