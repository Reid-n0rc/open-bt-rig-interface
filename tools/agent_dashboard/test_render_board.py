#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Tests for the generated Markdown agent board."""

from datetime import datetime, timezone
import unittest

from render_board import render_board


NOW = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)


def item(number, labels=(), **values):
    return {
        "number": number,
        "title": f"Task {number}",
        "url": f"https://example.test/{number}",
        "labels": [{"name": label} for label in labels],
        "createdAt": "2026-12-22T10:00:00Z",
        "updatedAt": "2026-12-22T17:00:00Z",
        **values,
    }


class RenderBoardTests(unittest.TestCase):
    def test_expired_claim_without_open_pr_is_hidden(self):
        issue = item(1, ["status:claimed"], updatedAt="2026-12-22T08:00:00Z")
        board = render_board([issue], [], [], now=NOW)
        self.assertNotIn("Task 1", board)

    def test_old_claim_with_open_linked_pr_remains_active(self):
        issue = item(1, ["status:claimed"], updatedAt="2026-12-22T08:00:00Z")
        pr = item(2, [], closingIssuesReferences=[{"number": 1}], author={"login": "maintainer"})
        board = render_board([issue], [pr], [], now=NOW)
        self.assertIn("Task 1", board)
        self.assertIn("maintainer", board)

    def test_structured_claim_uses_agent_and_expiration(self):
        issue = item(1, ["status:claimed"], updatedAt="2026-12-22T17:00:00Z")
        comments = [{
            "author": {"login": "codex-user"},
            "createdAt": "2026-12-22T17:00:00Z",
            "body": "## Claim\n- **Agent:** Codex\n- **Branch:** docs/1-example\n- **Lease-Until:** 2026-12-22T19:00:00Z\n- **Exclusive-Areas:** docs/\n- **Plan:** Do the work.",
        }]
        board = render_board([issue], [], [], claim_comments={1: comments}, now=NOW)
        self.assertIn("| Codex |", board)

        expired = comments[0] | {"body": comments[0]["body"].replace("19:00:00Z", "17:59:00Z")}
        board = render_board([issue], [], [], claim_comments={1: [expired]}, now=NOW)
        self.assertNotIn("Task 1", board)

    def test_only_open_review_prs_appear_in_queue(self):
        waiting = item(2, ["status:needs-review"])
        stale_closed = item(3, ["status:needs-review"], mergedAt="2026-12-22T17:30:00Z")
        board = render_board([], [waiting], [stale_closed], now=NOW)
        queue = board.split("## PRs Awaiting Review", 1)[1].split("## Recently Merged", 1)[0]
        recent = board.split("## Recently Merged", 1)[1]
        self.assertIn("Task 2", queue)
        self.assertNotIn("Task 3", queue)
        self.assertIn("Task 3", recent)
        self.assertNotIn("status:needs-review", recent)
        self.assertIn("Merged", recent)
        self.assertIn("2026-12-22T17:30:00Z", recent)

    def test_rows_use_update_time_and_escape_table_pipes(self):
        issue = item(1, ["agent-ready"], title="A | B", updatedAt="2026-12-22T17:45:00Z")
        board = render_board([issue], [], [], now=NOW)
        self.assertIn("A \\| B", board)
        self.assertIn("2026-12-22T17:45:00Z", board)

    def test_automation_pr_is_omitted_to_prevent_timestamp_loop(self):
        automation = item(2, ["status:needs-review"], headRefName="automation/agent-board")
        board = render_board([], [automation], [], now=NOW)
        self.assertNotIn("Task 2", board)

    def test_board_changing_pr_uses_stable_opened_time(self):
        board_pr = item(
            2,
            ["status:needs-review"],
            createdAt="2026-12-22T10:00:00Z",
            updatedAt="2026-12-22T17:45:00Z",
            files=[{"path": "AGENT-BOARD.md"}],
        )
        board = render_board([], [board_pr], [], now=NOW)
        self.assertIn("2026-12-22T10:00:00Z", board)
        self.assertNotIn("2026-12-22T17:45:00Z", board)

    def test_generated_board_pr_is_excluded_from_recent_merges(self):
        generated = item(
            9,
            [],
            mergedAt="2026-12-22T17:50:00Z",
            headRefName="automation/agent-board",
        )
        ordinary = item(8, [], mergedAt="2026-12-22T17:00:00Z", headRefName="docs/change")
        board = render_board([], [], [generated, ordinary], now=NOW)
        recent = board.split("## Recently Merged", 1)[1]
        self.assertNotIn("Task 9", recent)
        self.assertIn("Task 8", recent)

    def test_generated_merge_does_not_reduce_recent_real_pr_count(self):
        ordinary = [
            item(
                number,
                [],
                mergedAt=f"2026-12-{21 if number < 10 else 22}T{number:02}:00:00Z",
                headRefName=f"docs/{number}",
            )
            for number in range(1, 21)
        ]
        generated = item(
            99,
            [],
            mergedAt="2026-12-22T23:00:00Z",
            headRefName="automation/agent-board",
        )
        board = render_board([], [], ordinary + [generated], now=NOW)
        recent = board.split("## Recently Merged", 1)[1]
        self.assertEqual(sum("[Task " in line for line in recent.splitlines()), 20)
        self.assertIn("[Task 1]", recent)
        self.assertIn("[Task 20]", recent)
        self.assertNotIn("[Task 99]", recent)


if __name__ == "__main__":
    unittest.main()
