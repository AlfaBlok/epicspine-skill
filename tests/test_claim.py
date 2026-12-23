"""Claims (agent_team E63-S3/S4): `spines.py --claim ROW --by WHO` writes the claim into the row in one pushed commit;
a second claim is refused naming the holder; an expired lease can be taken; renew and release; a closed row is refused.
Temp repos only (a bare origin and two clones, as two hosts)."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skill" / "epic-spine" / "scripts"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
SPINE = """# EPIC-9: Things

Integration policy: main-direct

## Current State

Status: active

## Issue Ledger

| Issue | Role | Owner / Assignment | Title | Status | Depends On | PR/Branch | Base | Latest Evidence | Last Verified | Next Action |
|---|---|---|---|---|---|---|---|---|---|---|
| E9-S1 | Ticket worker | unassigned | One | ready | none | none | main | none | 2026-11-02 | worker |
| E9-S2 | Ticket worker | unassigned | Two | done (approved by Jordi 2026-11-02) | none | none | main | none | 2026-11-02 | none |
| E9-S3 | Ticket worker | run_W (delivered) | Three | review | none | none | main | card | 2026-11-02 | his press |
"""


def git(cwd: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True, env=ENV).stdout.strip()


class ClaimCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="claim-test-"))
        self.origin = self.tmp / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True, env=ENV)
        self.a = self.tmp / "hostA"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.a)], check=True, env=ENV, capture_output=True)
        (self.a / "docs" / "spines").mkdir(parents=True)
        (self.a / "docs" / "spines" / "epic-9.md").write_text(SPINE)
        git(self.a, "add", "-A")
        git(self.a, "commit", "-q", "-m", "seed")
        git(self.a, "push", "-q", "origin", "HEAD:main")
        self.b = self.tmp / "hostB"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.b)], check=True, env=ENV, capture_output=True)

    def tearDown(self) -> None:
        subprocess.run(["rm", "-rf", str(self.tmp)])

    def claim(self, repo: Path, *a: str, at: str = "2026-11-02T22:00Z") -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPTS / "spines.py"), "--repo", str(repo), *a], capture_output=True, text=True, env={**ENV, "EPICSPINE_CLAIM_NOW": at})

    def row(self, ref: str) -> str:
        git(self.b, "pull", "-q", "--ff-only")
        return next(l for l in (self.b / "docs/spines/epic-9.md").read_text().split("\n") if l.startswith(f"| {ref} |"))

    def test_claim_then_second_claim_refused_naming_holder(self) -> None:
        r = self.claim(self.a, "--claim", "E9-S1", "--by", "run_A")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("| run_A — claimed 2026-11-02T22:00Z, lease until 2026-11-03T00:00Z | One | active |", self.row("E9-S1"))
        self.assertEqual(git(self.origin, "log", "-1", "--format=%s", "main"), "Claim E9-S1: run_A (lease until 2026-11-03T00:00Z)")
        r2 = self.claim(self.b, "--claim", "E9-S1", "--by", "run_B", at="2026-11-02T23:00Z")
        self.assertEqual(r2.returncode, 3)
        self.assertIn("claimed by run_A until 2026-11-03T00:00Z", r2.stderr)

    def test_expired_lease_can_be_taken_renew_and_release(self) -> None:
        self.claim(self.a, "--claim", "E9-S1", "--by", "run_A", "--lease-min", "30")
        r = self.claim(self.b, "--claim", "E9-S1", "--by", "run_B", at="2026-11-02T23:00Z")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("run_B — claimed 2026-11-02T23:00Z", self.row("E9-S1"))
        r = self.claim(self.b, "--claim", "E9-S1", "--by", "run_B", "--renew", at="2026-11-02T23:30Z")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("run_B — claimed 2026-11-02T23:00Z, lease until 2026-11-03T01:30Z", self.row("E9-S1"))
        self.assertEqual(self.claim(self.a, "--claim", "E9-S1", "--by", "run_A", "--release").returncode, 3)  # not A's
        r = self.claim(self.b, "--claim", "E9-S1", "--by", "run_B", "--release", at="2026-11-02T23:40Z")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("| unassigned | One | ready |", self.row("E9-S1"))

    def test_a_card_waiting_on_him_stays_in_review(self) -> None:
        # agent_team E10-S125 (R47): a fix worker's claim on a row in review never takes its card out of his inbox
        r = self.claim(self.a, "--claim", "E9-S3", "--by", "run_F")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("| run_F — claimed 2026-11-02T22:00Z, lease until 2026-11-03T00:00Z | Three | review |", self.row("E9-S3"))
        r = self.claim(self.a, "--claim", "E9-S3", "--by", "run_F", "--release", at="2026-11-02T22:30Z")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("| run_F (delivered) | Three | review |", self.row("E9-S3"))

    def test_closed_or_missing_row_refused(self) -> None:
        self.assertEqual(self.claim(self.a, "--claim", "E9-S2", "--by", "run_A").returncode, 4)
        self.assertEqual(self.claim(self.a, "--claim", "E9-S9", "--by", "run_A").returncode, 5)

    def test_a_row_out_of_columns_is_refused_untouched(self) -> None:
        # agent_team E6-S233: E6-S213's row had a twelfth cell; a claim must not write by column into it
        f = self.a / "docs" / "spines" / "epic-9.md"
        f.write_text(f.read_text().replace("| E9-S1 | Ticket worker | unassigned | One |", "| E9-S1 | Ticket worker | unassigned | run_X (vps3) — review | One |"))
        git(self.a, "commit", "-qam", "break")
        git(self.a, "push", "-q", "origin", "HEAD:main")
        r = self.claim(self.a, "--claim", "E9-S1", "--by", "run_A")
        self.assertEqual(r.returncode, 6, r.stderr)
        self.assertIn("12 cells but its header has 11", r.stderr)
        self.assertIn("| unassigned | run_X (vps3) — review | One | ready |", self.row("E9-S1"))

    def test_a_racing_push_is_rechecked(self) -> None:
        # host B's checkout is behind (it never pulled A's claim); its claim clones origin fresh and sees A's lease
        self.claim(self.a, "--claim", "E9-S1", "--by", "run_A")
        r = self.claim(self.b, "--claim", "E9-S1", "--by", "run_B", "--no-pull")
        self.assertEqual(r.returncode, 3)
        self.assertEqual(git(self.origin, "rev-list", "--count", "main"), "2")  # seed + A's claim only

    def test_others_writing_never_lose_a_claim(self) -> None:
        # agent_team E10-S229: a claim gave up after three tries while others wrote in the same repo, and the worker stood
        # still for minutes. Every push here takes a second to be checked, as a real one does.
        rows = [f"E9-S{n}" for n in (1, 4, 5, 6, 7)]
        f = self.a / "docs/spines/epic-9.md"
        f.write_text(f.read_text() + "".join(f"| {r} | Ticket worker | unassigned | More | ready | none | none | main | none | 2026-11-02 | worker |\n" for r in rows[1:]))
        git(self.a, "commit", "-qam", "more rows")
        git(self.a, "push", "-q", "origin", "HEAD:main")
        hooks = self.tmp / "hooks"
        hooks.mkdir()
        (hooks / "pre-push").write_text("#!/bin/sh\nsleep 1\n")
        (hooks / "pre-push").chmod(0o755)
        (self.tmp / "gitconfig").write_text(f"[core]\n\thooksPath = {hooks}\n")
        env = {**ENV, "GIT_CONFIG_GLOBAL": str(self.tmp / "gitconfig"), "EPICSPINE_CLAIM_NOW": "2026-11-02T22:00Z"}
        stop, written = threading.Event(), []

        def writer() -> None:
            while not stop.is_set():
                git(self.b, "fetch", "-q", "origin")
                git(self.b, "reset", "-q", "--hard", "origin/main")
                (self.b / "notes.md").write_text(f"note {len(written)}\n")
                git(self.b, "add", "-A")
                git(self.b, "commit", "-q", "-m", f"note {len(written)}")
                written.append(subprocess.run(["git", "-C", str(self.b), "push", "-q", "origin", "HEAD:main"], env=ENV, capture_output=True).returncode)
                stop.wait(5)

        got: dict = {}

        def claims(row: str) -> None:
            t = time.monotonic()
            r = subprocess.run([sys.executable, str(SCRIPTS / "spines.py"), "--repo", str(self.a), "--claim", row, "--by", f"run_{row}", "--no-pull"], capture_output=True, text=True, env=env)
            got[row] = (r.returncode, r.stderr, time.monotonic() - t)

        w = threading.Thread(target=writer)
        w.start()
        all_ = [threading.Thread(target=claims, args=(r,)) for r in rows]
        for t in all_:
            t.start()
        for t in all_:
            t.join()
        stop.set()
        w.join()
        self.assertIn(0, written)
        text = git(self.origin, "show", "main:docs/spines/epic-9.md")
        for r in rows:
            self.assertEqual(got[r][0], 0, got[r][1])
            self.assertLess(got[r][2], 15)
            self.assertIn(f"run_{r} — claimed", text)

    def test_a_push_refused_for_another_reason_says_it(self) -> None:
        hook = self.origin / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'this server is read only today' >&2\nexit 1\n")
        hook.chmod(0o755)
        r = self.claim(self.a, "--claim", "E9-S1", "--by", "run_A")
        self.assertEqual(r.returncode, 75)
        self.assertIn("this server is read only today", r.stderr)


if __name__ == "__main__":
    unittest.main()
