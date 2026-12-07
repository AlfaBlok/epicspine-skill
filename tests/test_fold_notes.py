"""agent_team E48-S278: a merge keeps both cards in one (pre_commit.fold_notes)."""
from __future__ import annotations

import sys
import unittest

import test_epic_log as T

sys.path.insert(0, str(T.SCRIPTS))
import pre_commit  # noqa: E402

HEAD = "| Row | Owner | Title | Status | Evidence |\n|---|---|---|---|---|\n"


def table(s20: str, s22: str) -> str:
    return HEAD + f"| OO-S20 | Ticket worker | Phone list | {s20} | x |\n| OO-S22 | Ticket worker | Four phones compared | {s22} | x |\n"


class FoldNotes(unittest.TestCase):
    def test_either_way_into_an_open_row_passes(self) -> None:
        # vn_3b66bcc6: "It's not that we keep the newer or we keep the older": the open card shows both
        self.assertEqual(pre_commit.fold_notes("s.md", table("review", "done (folded into OO-S20)"), table("review", "review")), ([], []))
        self.assertEqual(pre_commit.fold_notes("s.md", table("done (folded into OO-S22)", "review"), table("review", "review")), ([], []))

    def test_fold_into_a_parked_row_blocks(self) -> None:
        block, warn = pre_commit.fold_notes("s.md", table("parked (by Jordi 2026-12-07)", "done (folded into OO-S20)"), table("parked (by Jordi 2026-12-07)", "review"))
        self.assertEqual(len(block), 1)
        self.assertIn("never reaches him", block[0])
        self.assertEqual(warn, [])

    def test_fold_into_a_closed_row_blocks(self) -> None:
        block, _ = pre_commit.fold_notes("s.md", table("done (approved by Jordi 2026-12-06)", "done (folded into OO-S20)"), table("done (approved by Jordi 2026-12-06)", "active"))
        self.assertEqual(len(block), 1)

    def test_his_own_fold_passes(self) -> None:
        new = table("parked", "done (folded into OO-S20 by Jordi 2026-12-06)")
        self.assertEqual(pre_commit.fold_notes("s.md", new, table("parked", "review")), ([], []))

    def test_untouched_old_fold_is_left_alone(self) -> None:
        t = table("parked", "done (folded into OO-S20)")
        self.assertEqual(pre_commit.fold_notes("s.md", t, t), ([], []))


if __name__ == "__main__":
    unittest.main()
