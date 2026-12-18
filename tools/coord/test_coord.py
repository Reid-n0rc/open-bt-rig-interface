# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Unit tests for tools/coord/coord.py (zero network / live gh calls).

Run: python3 -m unittest discover -v -s tools/coord -p 'test_*.py'
"""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

import coord


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


class FakeRunner:
    """Deterministic command runner for CLI tests without invoking git or gh."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[list[str]] = []

    def __call__(self, cmd: list[str]) -> coord.CmdResult:
        self.calls.append(list(cmd))
        return self.handler(cmd)


def run_cli(
    argv: list[str],
    *,
    runner: FakeRunner,
    now: datetime | None = None,
) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = coord.main(argv, runner=runner, now=now)
    return code, out.getvalue(), err.getvalue()


class ClaimFormattingAndParsingTest(unittest.TestCase):
    def test_round_trip_multiple_areas_and_backticks(self):
        lease = utc(2026, 12, 18, 20, 0, 0)
        body = coord.format_claim_comment(
            agent="codex-1",
            branch="docs/99-multi-agent-coordination",
            lease_until=lease,
            exclusive_areas=["tools/coord/", "tools/README.md"],
            plan="Implement coordination CLI and unit tests",
        )
        self.assertIn("### Claim", body)
        self.assertIn("- **Branch:** `docs/99-multi-agent-coordination`", body)
        self.assertIn("- **Lease-Until:** `2026-12-18T20:00:00Z`", body)
        self.assertIn("- **Exclusive-Areas:** `tools/coord/`, `tools/README.md`", body)

        parsed = coord.parse_claim_comment(body, comment_id="IC_1", author="n0rc", issue_number=99)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.agent, "codex-1")
        self.assertEqual(parsed.branch, "docs/99-multi-agent-coordination")
        self.assertEqual(parsed.lease_until, lease)
        self.assertEqual(parsed.exclusive_areas, ["tools/coord/", "tools/README.md"])
        self.assertEqual(parsed.plan, "Implement coordination CLI and unit tests")
        self.assertEqual(parsed.issue_number, 99)

    def test_round_trip_none_areas_and_empty_plan(self):
        body = coord.format_claim_comment(
            agent="agent-a",
            branch="docs/10-notes",
            lease_until="2026-12-18T20:00:00Z",
            exclusive_areas=["none"],
            plan="",
        )
        self.assertIn("- **Exclusive-Areas:** `none`", body)
        self.assertIn("- **Plan:**", body)

        parsed = coord.parse_claim_comment(body)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.exclusive_areas, [])
        self.assertEqual(parsed.plan, "")

    def test_parse_unbackticked_markdown_and_offset_timestamp(self):
        raw = (
            "### Claim\n"
            "- **Agent:** human-alice\n"
            "- **Branch:** fw/42-ptt-timer\n"
            "- **Lease-Until:** 2026-12-18T21:00:00+01:00\n"
            "- **Exclusive-Areas:** firmware/app/ptt.c, firmware/test/test_ptt.c\n"
            "- **Plan:** Add TX watchdog tests\n"
        )
        parsed = coord.parse_claim_comment(raw)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.lease_until, utc(2026, 12, 18, 20, 0, 0))
        self.assertEqual(parsed.exclusive_areas, ["firmware/app/ptt.c", "firmware/test/test_ptt.c"])

    def test_non_claim_comment_returns_none(self):
        self.assertIsNone(coord.parse_claim_comment("Looks good to me!"))
        self.assertIsNone(coord.parse_claim_comment("### Claim\n- **Agent:** missing-fields"))

    def test_format_validation_rejects_empty_agent_or_branch(self):
        with self.assertRaises(ValueError):
            coord.format_claim_comment("", "docs/1-a", utc(2026, 12, 18, 20))
        with self.assertRaises(ValueError):
            coord.format_claim_comment("a", "", utc(2026, 12, 18, 20))


class ClaimStateMachineTest(unittest.TestCase):
    def test_earliest_comment_race_tie_breaker(self):
        body_a = coord.format_claim_comment("agent-a", "fw/12-a", utc(2026, 12, 18, 20))
        body_b = coord.format_claim_comment("agent-b", "fw/12-b", utc(2026, 12, 18, 20))
        # Deliberately pass later comment first to verify chronological sorting.
        comments = [
            {"id": "2", "author": {"login": "bob"}, "createdAt": "2026-12-18T16:00:02Z", "body": body_b},
            {"id": "1", "author": {"login": "alice"}, "createdAt": "2026-12-18T16:00:01Z", "body": body_a},
        ]
        history = coord.parse_claims(comments, issue_number=12)
        self.assertIsNotNone(history.active)
        assert history.active is not None
        self.assertEqual(history.active.agent, "agent-a")
        self.assertEqual(history.active.status, "active")
        self.assertEqual(len(history.inactive), 1)
        self.assertEqual(history.inactive[0].agent, "agent-b")
        self.assertEqual(history.inactive[0].status, "lost-race")

    def test_loser_withdrawal_same_github_user_does_not_clear_winner(self):
        body_a = coord.format_claim_comment("agent-a", "fw/12-a", utc(2026, 12, 18, 20))
        body_b = coord.format_claim_comment("agent-b", "fw/12-b", utc(2026, 12, 18, 20))
        comments = [
            {"id": "1", "author": {"login": "n0rc"}, "createdAt": "2026-12-18T16:00:01Z", "body": body_a},
            {"id": "2", "author": {"login": "n0rc"}, "createdAt": "2026-12-18T16:00:02Z", "body": body_b},
            {
                "id": "3",
                "author": {"login": "n0rc"},
                "createdAt": "2026-12-18T16:00:05Z",
                "body": "Withdrawal: lost earliest-comment race to agent-a.\nAgent: agent-b",
            },
        ]
        history = coord.parse_claims(comments)
        self.assertIsNotNone(history.active)
        assert history.active is not None
        self.assertEqual(history.active.agent, "agent-a")
        self.assertEqual(history.inactive[0].agent, "agent-b")
        self.assertEqual(history.inactive[0].status, "withdrawn")

    def test_withdrawal_and_release_clear_claim_and_allow_reclaim(self):
        body_a = coord.format_claim_comment("agent-a", "fw/12-a", utc(2026, 12, 18, 20))
        body_b = coord.format_claim_comment("agent-b", "fw/12-b", utc(2026, 12, 18, 22))
        comments = [
            {"id": "1", "author": "alice", "createdAt": "2026-12-18T16:00:00Z", "body": body_a},
            {"id": "2", "author": "alice", "createdAt": "2026-12-18T16:30:00Z", "body": "Withdrawal: blocked on hardware"},
            {"id": "3", "author": "bob", "createdAt": "2026-12-18T17:00:00Z", "body": body_b},
            {"id": "4", "author": "bob", "createdAt": "2026-12-18T18:00:00Z", "body": "Release: PR opened"},
        ]
        history = coord.parse_claims(comments)
        self.assertIsNone(history.active)
        self.assertEqual([c.status for c in history.inactive], ["withdrawn", "released"])
        self.assertEqual(history.inactive[0].ended_reason, "blocked on hardware")
        self.assertEqual(history.inactive[1].ended_reason, "PR opened")

    def test_heartbeat_extends_active_lease(self):
        body = coord.format_claim_comment("agent-a", "fw/12-a", utc(2026, 12, 18, 20))
        comments = [
            {"id": "1", "author": "alice", "createdAt": "2026-12-18T16:00:00Z", "body": body},
            {
                "id": "2",
                "author": "alice",
                "createdAt": "2026-12-18T19:30:00Z",
                "body": "Heartbeat: Lease-Until 2026-12-18T23:30:00Z",
            },
            # Different author's heartbeat must not extend alice's lease.
            {
                "id": "3",
                "author": "bob",
                "createdAt": "2026-12-18T19:45:00Z",
                "body": "Heartbeat: Lease-Until 2026-12-19T12:00:00Z",
            },
        ]
        history = coord.parse_claims(comments)
        self.assertIsNotNone(history.active)
        assert history.active is not None
        self.assertEqual(history.active.lease_until, utc(2026, 12, 18, 23, 30, 0))
        self.assertEqual(history.active.last_heartbeat_at, utc(2026, 12, 18, 19, 30, 0))

    def test_takeover_supersedes_active_claim(self):
        body_a = coord.format_claim_comment("agent-a", "fw/12-a", utc(2026, 12, 18, 20))
        body_b = coord.format_claim_comment(
            "agent-b",
            "fw/12-b",
            utc(2026, 12, 19, 4),
            takeover_reason="Taking over stale claim from agent-a",
        )
        comments = [
            {"id": "1", "author": "alice", "createdAt": "2026-12-18T16:00:00Z", "body": body_a},
            {"id": "2", "author": "bob", "createdAt": "2026-12-19T00:00:00Z", "body": body_b},
        ]
        history = coord.parse_claims(comments)
        self.assertIsNotNone(history.active)
        assert history.active is not None
        self.assertEqual(history.active.agent, "agent-b")
        self.assertEqual(len(history.inactive), 1)
        self.assertEqual(history.inactive[0].agent, "agent-a")
        self.assertEqual(history.inactive[0].status, "taken-over")


class LeaseLivenessTest(unittest.TestCase):
    def setUp(self):
        self.claim = coord.Claim(
            agent="agent-a",
            branch="fw/12-a",
            lease_until=utc(2026, 12, 18, 20, 0, 0),
            exclusive_areas=["firmware/app/"],
        )

    def test_active_ttl(self):
        self.assertTrue(coord.is_lease_active(self.claim, utc(2026, 12, 18, 19, 59, 0)))
        self.assertTrue(coord.is_lease_active(self.claim, utc(2026, 12, 18, 20, 0, 0)))

    def test_expired_ttl_kept_alive_by_recent_remote_push(self):
        now = utc(2026, 12, 18, 22, 0, 0)
        recent_push = now - timedelta(hours=2)
        stale_push = now - timedelta(hours=5)
        self.assertTrue(
            coord.is_lease_active(self.claim, now, last_branch_push_utc=recent_push, ttl_hours=4)
        )
        self.assertFalse(
            coord.is_lease_active(self.claim, now, last_branch_push_utc=stale_push, ttl_hours=4)
        )

    def test_expired_ttl_kept_alive_by_open_pr(self):
        now = utc(2026, 12, 19, 10, 0, 0)
        self.assertTrue(coord.is_lease_active(self.claim, now, has_open_pr=True))

    def test_truly_stale_lease(self):
        now = utc(2026, 12, 18, 20, 0, 1)
        self.assertFalse(coord.is_lease_active(self.claim, now))

    def test_non_active_status_is_never_alive(self):
        self.claim.status = "released"
        self.assertFalse(
            coord.is_lease_active(self.claim, utc(2026, 12, 18, 17, 0, 0), has_open_pr=True)
        )
        self.assertFalse(coord.is_lease_active(None, utc(2026, 12, 18, 17, 0, 0)))


class AreaOverlapAndConflictsTest(unittest.TestCase):
    def test_exact_and_directory_prefix_overlap(self):
        self.assertTrue(coord.areas_overlap(["tools/coord/coord.py"], ["tools/coord/coord.py"]))
        self.assertTrue(coord.areas_overlap(["tools/coord/"], ["tools/coord/coord.py"]))
        self.assertTrue(coord.areas_overlap(["tools/coord/coord.py"], ["tools/coord"]))
        self.assertFalse(coord.areas_overlap(["tools/coord"], ["tools/coord_extra/foo.py"]))
        self.assertFalse(coord.areas_overlap(["firmware/app/ptt.c"], ["tools/coord/coord.py"]))

    def test_none_and_empty_never_overlap(self):
        self.assertFalse(coord.areas_overlap(["none"], ["tools/coord/coord.py"]))
        self.assertFalse(coord.areas_overlap([], ["tools/coord/coord.py"]))
        self.assertFalse(coord.areas_overlap(["none"], ["none"]))

    def test_kicad_tier_b_single_writer_awareness(self):
        # Coupled Tier B board-project files in the same directory conflict.
        self.assertTrue(
            coord.areas_overlap(
                ["hardware/boards/interface/revA/interface.kicad_pcb"],
                ["hardware/boards/interface/revA/interface.kicad_pro"],
            )
        )
        self.assertTrue(
            coord.areas_overlap(
                ["hardware/boards/interface/revA/interface.kicad_pcb"],
                ["hardware/boards/interface/revA/sym-lib-table"],
            )
        )
        self.assertTrue(
            coord.areas_overlap(
                ["hardware/boards/interface/revA/fp-lib-table"],
                ["hardware/boards/interface/revA/interface.kicad_pro"],
            )
        )
        # Same shared symbol library conflicts as Tier B.
        overlaps = coord.find_area_overlaps(
            ["hardware/lib/symbols/rig.kicad_sym"],
            ["hardware/lib/symbols/rig.kicad_sym"],
        )
        self.assertEqual(len(overlaps), 1)
        self.assertEqual(overlaps[0][2], "kicad-tier-b")

        # Separate board directories do NOT conflict.
        self.assertFalse(
            coord.areas_overlap(
                ["hardware/boards/interface/revA/interface.kicad_pcb"],
                ["hardware/boards/other/revA/other.kicad_pcb"],
            )
        )
        # Distinct schematic sub-sheets in the same board dir do NOT conflict.
        self.assertFalse(
            coord.areas_overlap(
                ["hardware/boards/interface/revA/power.kicad_sch"],
                ["hardware/boards/interface/revA/audio.kicad_sch"],
            )
        )
        # Distinct symbol libraries do NOT conflict.
        self.assertFalse(
            coord.areas_overlap(
                ["hardware/lib/symbols/a.kicad_sym"],
                ["hardware/lib/symbols/b.kicad_sym"],
            )
        )

    def test_find_conflicts_against_active_claims_and_open_prs(self):
        active_claims = [
            coord.Claim(
                agent="agent-hw",
                branch="hw/14-layout",
                lease_until=utc(2026, 12, 18, 22),
                exclusive_areas=["hardware/boards/interface/revA/interface.kicad_pcb"],
                issue_number=14,
            )
        ]
        open_prs = [
            {
                "number": 55,
                "headRefName": "tools/50-ci",
                "files": [{"path": "tools/coord/coord.py"}, {"path": "tools/README.md"}],
            }
        ]

        # Conflict with both a KiCad Tier B claim and an open PR file
        conflicts = coord.find_conflicts(
            ["hardware/boards/interface/revA/interface.kicad_pro", "tools/coord/"],
            active_claims,
            open_prs,
        )
        self.assertEqual(len(conflicts), 2)
        claim_conflict = next(c for c in conflicts if c.kind == "claim")
        pr_conflict = next(c for c in conflicts if c.kind == "pr")
        self.assertTrue(claim_conflict.kicad_tier_b)
        self.assertIn("KiCad Tier B", claim_conflict.message)
        self.assertEqual(pr_conflict.number, 55)
        self.assertFalse(pr_conflict.kicad_tier_b)

        # Disjoint areas yield zero conflicts
        self.assertEqual(coord.find_conflicts(["firmware/app/"], active_claims, open_prs), [])


class WorktreeAndCleanupTest(unittest.TestCase):
    def test_default_worktree_path(self):
        repo = Path("/Users/dev/GitHub/open-bt-rig-interface")
        self.assertEqual(
            coord.default_worktree_path(repo, 99, "docs/99-multi-agent-coordination"),
            Path("/Users/dev/GitHub/open-bt-rig-interface-wt/99-multi-agent-coordination"),
        )
        self.assertEqual(
            coord.default_worktree_path(repo, 12, "hw/power-front-end"),
            Path("/Users/dev/GitHub/open-bt-rig-interface-wt/12-power-front-end"),
        )
        self.assertEqual(
            coord.default_worktree_path(repo, 7, "fw/7"),
            Path("/Users/dev/GitHub/open-bt-rig-interface-wt/7"),
        )

    def test_parse_worktree_porcelain(self):
        porcelain = (
            "worktree /repo/open-bt-rig-interface\n"
            "HEAD 1111111111111111111111111111111111111111\n"
            "branch refs/heads/dev\n"
            "\n"
            "worktree /repo/open-bt-rig-interface-wt/99-multi-agent\n"
            "HEAD 2222222222222222222222222222222222222222\n"
            "branch refs/heads/docs/99-multi-agent\n"
            "\n"
            "worktree /repo/open-bt-rig-interface-wt/detached-one\n"
            "HEAD 3333333333333333333333333333333333333333\n"
            "detached\n"
            "locked busy\n"
            "\n"
            "worktree /repo/open-bt-rig-interface-wt/40-gone\n"
            "HEAD 4444444444444444444444444444444444444444\n"
            "branch refs/heads/fw/40-gone\n"
            "prunable gitdir file points to non-existent location\n"
        )
        wts = coord.parse_worktree_porcelain(porcelain)
        self.assertEqual(len(wts), 4)
        self.assertTrue(wts[0].is_primary)
        self.assertEqual(wts[0].branch, "dev")
        self.assertFalse(wts[1].is_primary)
        self.assertEqual(wts[1].branch, "docs/99-multi-agent")
        self.assertTrue(wts[2].detached)
        self.assertTrue(wts[2].locked)
        self.assertTrue(wts[3].prunable)

    def test_find_cleanup_candidates_preserves_primary_and_active(self):
        worktrees = [
            coord.Worktree(Path("/repo"), branch="dev", is_primary=True),
            coord.Worktree(Path("/repo-wt/10-merged"), branch="fw/10-merged"),
            coord.Worktree(Path("/repo-wt/20-closed"), branch="docs/20-closed"),
            coord.Worktree(Path("/repo-wt/30-active"), branch="fw/30-active"),
            coord.Worktree(Path("/repo-wt/agent-live"), branch="worktree-agent-live"),
            coord.Worktree(Path("/repo-wt/40-gone"), branch="fw/40-gone", prunable=True),
        ]
        branches = [
            "dev",
            "main",
            "fw/10-merged",
            "docs/20-closed",
            "fw/30-active",
            "fw/31-unmerged-local",
            "worktree-agent-live",
            "worktree-agent-dead123",
        ]
        plan = coord.find_cleanup_candidates(
            worktrees=worktrees,
            branches=branches,
            merged_branches=["dev", "fw/10-merged"],
            closed_issues=[20],
        )

        wt_targets = [c.target for c in plan.worktrees]
        br_targets = [c.target for c in plan.branches]

        self.assertEqual(
            wt_targets,
            ["/repo-wt/10-merged", "/repo-wt/20-closed", "/repo-wt/40-gone"],
        )
        self.assertEqual(
            br_targets,
            ["fw/10-merged", "docs/20-closed", "worktree-agent-dead123"],
        )
        # Never touch primary checkout, protected branches, or active branches.
        self.assertNotIn("/repo", wt_targets)
        self.assertNotIn("dev", br_targets)
        self.assertNotIn("main", br_targets)
        self.assertNotIn("fw/30-active", br_targets)
        self.assertNotIn("fw/31-unmerged-local", br_targets)
        self.assertNotIn("worktree-agent-live", br_targets)

    def test_primary_checkout_on_merged_issue_branch_is_never_removed(self):
        worktrees = [
            coord.Worktree(Path("/repo"), branch="fw/10-merged", is_primary=True),
        ]
        plan = coord.find_cleanup_candidates(
            worktrees=worktrees,
            branches=["dev", "fw/10-merged"],
            merged_branches=["fw/10-merged"],
            closed_issues=[10],
        )
        self.assertTrue(plan.is_empty)


class CliSubcommandsTest(unittest.TestCase):
    def test_status_json_and_human(self):
        now = utc(2026, 12, 18, 21, 0, 0)
        active_body = coord.format_claim_comment(
            "agent-a", "fw/10-a", utc(2026, 12, 18, 23), ["firmware/app/"], "Work on PTT"
        )
        stale_body = coord.format_claim_comment(
            "agent-b", "docs/11-b", utc(2026, 12, 18, 18), ["docs/"], "Old doc"
        )
        issues_payload = [
            {"number": 10, "title": "PTT fix", "comments": [{"body": active_body, "createdAt": "2026-12-18T19:00:00Z"}]},
            {"number": 11, "title": "Old doc", "comments": [{"body": stale_body, "createdAt": "2026-12-18T14:00:00Z"}]},
        ]
        prs_payload = [
            {"number": 21, "title": "WIP PTT", "headRefName": "fw/10-a", "isDraft": True, "files": [{"path": "firmware/app/ptt.c"}]},
        ]
        wt_porcelain = "worktree /repo\nHEAD aaa\nbranch refs/heads/dev\n"

        def handler(cmd: list[str]) -> coord.CmdResult:
            if cmd[:3] == ["gh", "issue", "list"]:
                return coord.CmdResult(0, json.dumps(issues_payload))
            if cmd[:3] == ["gh", "pr", "list"]:
                return coord.CmdResult(0, json.dumps(prs_payload))
            if cmd[:3] == ["git", "worktree", "list"]:
                return coord.CmdResult(0, wt_porcelain)
            if cmd[:2] == ["git", "log"]:
                return coord.CmdResult(1, "", "not found")
            return coord.CmdResult(1, "", f"unexpected: {cmd}")

        runner = FakeRunner(handler)
        code, stdout, stderr = run_cli(["status", "--json"], runner=runner, now=now)
        self.assertEqual(code, 0, stderr)
        data = json.loads(stdout)
        self.assertEqual(len(data["claims"]), 2)
        self.assertEqual(data["claims"][0]["state"], "active")
        self.assertTrue(data["claims"][0]["has_open_pr"])
        self.assertEqual(data["claims"][1]["state"], "stale")
        self.assertEqual(len(data["open_prs"]), 1)
        self.assertEqual(len(data["worktrees"]), 1)

        code2, stdout2, _ = run_cli(["status"], runner=runner, now=now)
        self.assertEqual(code2, 0)
        self.assertIn("#10 [ACTIVE] [PR open]", stdout2)
        self.assertIn("#11 [STALE]", stdout2)

    def test_claim_dry_run_makes_no_mutations(self):
        now = utc(2026, 12, 18, 16, 0, 0)

        def handler(cmd: list[str]) -> coord.CmdResult:
            if cmd[:3] == ["gh", "issue", "view"]:
                return coord.CmdResult(0, json.dumps({"number": 99, "title": "Coord", "comments": []}))
            if cmd[:3] == ["gh", "issue", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["gh", "pr", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["git", "worktree", "list"]:
                return coord.CmdResult(0, "worktree /repos/open-bt-rig-interface\nHEAD abc\nbranch refs/heads/dev\n")
            return coord.CmdResult(1, "", f"unexpected mutation: {cmd}")

        runner = FakeRunner(handler)
        code, stdout, stderr = run_cli(
            [
                "claim", "99",
                "--agent", "agent-1",
                "--branch", "docs/99-multi-agent-coordination",
                "--area", "tools/coord/",
                "--plan", "Add CLI",
                "--worktree",
                "--dry-run",
            ],
            runner=runner,
            now=now,
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("[dry-run] Would post claim comment on issue #99", stdout)
        self.assertIn("/repos/open-bt-rig-interface-wt/99-multi-agent-coordination", stdout)
        # Ensure zero mutating gh or git calls occurred
        self.assertFalse(any(c[:3] == ["gh", "issue", "comment"] for c in runner.calls))
        self.assertFalse(any(c[:3] == ["gh", "issue", "edit"] for c in runner.calls))
        self.assertFalse(any(c[:3] == ["git", "worktree", "add"] for c in runner.calls))

    def test_claim_rejects_open_pr_conflict(self):
        now = utc(2026, 12, 18, 16, 0, 0)

        def handler(cmd: list[str]) -> coord.CmdResult:
            if cmd[:3] == ["gh", "issue", "view"]:
                return coord.CmdResult(0, json.dumps({"number": 99, "title": "Coord", "comments": []}))
            if cmd[:3] == ["gh", "issue", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["gh", "pr", "list"]:
                return coord.CmdResult(
                    0,
                    json.dumps([{"number": 77, "headRefName": "hw/77-pcb", "files": [{"path": "hardware/boards/interface/revA/interface.kicad_pcb"}]}]),
                )
            return coord.CmdResult(1, "", f"unexpected: {cmd}")

        runner = FakeRunner(handler)
        code, _, stderr = run_cli(
            [
                "claim", "99",
                "--agent", "agent-1",
                "--branch", "hw/99-pro",
                "--area", "hardware/boards/interface/revA/interface.kicad_pro",
            ],
            runner=runner,
            now=now,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("PR #77", stderr)
        self.assertIn("KiCad Tier B", stderr)
        self.assertFalse(any(c[:3] == ["gh", "issue", "comment"] for c in runner.calls))

    def test_claim_race_loss_posts_withdrawal_and_fails(self):
        now = utc(2026, 12, 18, 16, 0, 0)
        view_calls = {"n": 0}
        competitor_body = coord.format_claim_comment("agent-early", "docs/99-early", utc(2026, 12, 18, 20))
        posted_comments: list[str] = []

        def handler(cmd: list[str]) -> coord.CmdResult:
            if cmd[:3] == ["gh", "issue", "view"]:
                view_calls["n"] += 1
                if view_calls["n"] == 1:
                    return coord.CmdResult(0, json.dumps({"number": 99, "title": "Coord", "comments": []}))
                # On verification re-read, competitor arrived 1 second earlier.
                return coord.CmdResult(
                    0,
                    json.dumps(
                        {
                            "number": 99,
                            "comments": [
                                {"id": "1", "author": {"login": "n0rc"}, "createdAt": "2026-12-18T16:00:00Z", "body": competitor_body},
                                {"id": "2", "author": {"login": "n0rc"}, "createdAt": "2026-12-18T16:00:01Z", "body": posted_comments[0]},
                            ],
                        }
                    ),
                )
            if cmd[:3] == ["gh", "issue", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["gh", "pr", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["gh", "issue", "comment"]:
                posted_comments.append(cmd[cmd.index("--body") + 1])
                return coord.CmdResult(0, "")
            if cmd[:3] == ["gh", "issue", "edit"]:
                return coord.CmdResult(0, "")
            return coord.CmdResult(1, "", f"unexpected: {cmd}")

        runner = FakeRunner(handler)
        code, _, stderr = run_cli(
            ["claim", "99", "--agent", "agent-late", "--branch", "docs/99-late"],
            runner=runner,
            now=now,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("lost concurrent claim race", stderr)
        self.assertEqual(len(posted_comments), 2)
        self.assertTrue(posted_comments[1].startswith("Withdrawal:"))
        self.assertIn("Agent: agent-late", posted_comments[1])

    def test_claim_success_with_worktree_and_force_takeover(self):
        now = utc(2026, 12, 18, 22, 0, 0)
        stale_body = coord.format_claim_comment("agent-old", "docs/99-old", utc(2026, 12, 18, 17))
        posted_comments: list[str] = []
        view_calls = {"n": 0}

        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = Path(tmp) / "open-bt-rig-interface"
            repo_dir.mkdir()

            def handler(cmd: list[str]) -> coord.CmdResult:
                if cmd[:3] == ["gh", "issue", "view"]:
                    view_calls["n"] += 1
                    comments = [{"id": "1", "author": "alice", "createdAt": "2026-12-18T13:00:00Z", "body": stale_body}]
                    if view_calls["n"] > 1:
                        comments.append(
                            {"id": "2", "author": "bob", "createdAt": "2026-12-18T22:00:00Z", "body": posted_comments[0]}
                        )
                    return coord.CmdResult(0, json.dumps({"number": 99, "title": "Coord", "comments": comments}))
                if cmd[:3] == ["gh", "issue", "list"]:
                    return coord.CmdResult(0, "[]")
                if cmd[:3] == ["gh", "pr", "list"]:
                    return coord.CmdResult(0, "[]")
                if cmd[:2] == ["git", "log"]:
                    return coord.CmdResult(1, "")
                if cmd[:3] == ["git", "worktree", "list"]:
                    return coord.CmdResult(0, f"worktree {repo_dir}\nHEAD aaa\nbranch refs/heads/dev\n")
                if cmd[:3] == ["gh", "issue", "comment"]:
                    posted_comments.append(cmd[cmd.index("--body") + 1])
                    return coord.CmdResult(0, "")
                if cmd[:3] == ["gh", "issue", "edit"]:
                    return coord.CmdResult(0, "")
                if cmd[:3] == ["git", "fetch", "origin"]:
                    return coord.CmdResult(0, "")
                if cmd[:2] == ["git", "show-ref"]:
                    return coord.CmdResult(1, "")
                if cmd[:3] == ["git", "worktree", "add"]:
                    return coord.CmdResult(0, "")
                return coord.CmdResult(1, "", f"unexpected: {cmd}")

            # Without --force-takeover, fails cleanly.
            runner1 = FakeRunner(handler)
            code1, _, err1 = run_cli(
                ["claim", "99", "--agent", "agent-new", "--branch", "docs/99-multi"],
                runner=runner1,
                now=now,
            )
            self.assertNotEqual(code1, 0)
            self.assertIn("--force-takeover", err1)

            # With --force-takeover and --worktree, succeeds and creates sibling worktree.
            view_calls["n"] = 0
            runner2 = FakeRunner(handler)
            code2, out2, err2 = run_cli(
                [
                    "claim", "99",
                    "--agent", "agent-new",
                    "--branch", "docs/99-multi",
                    "--force-takeover",
                    "--worktree",
                ],
                runner=runner2,
                now=now,
            )
            self.assertEqual(code2, 0, err2)
            self.assertIn("Claimed issue #99", out2)
            self.assertIn("- **Takeover:** Taking over stale claim from agent-old", posted_comments[0])
            expected_wt = str(Path(tmp) / "open-bt-rig-interface-wt" / "99-multi")
            self.assertIn(
                ["git", "worktree", "add", "-b", "docs/99-multi", expected_wt, "origin/dev"],
                runner2.calls,
            )

    def test_heartbeat_and_release_cli(self):
        now = utc(2026, 12, 18, 16, 0, 0)
        runner = FakeRunner(lambda cmd: coord.CmdResult(0, ""))

        code, out, _ = run_cli(["heartbeat", "99", "--ttl-hours", "6", "--dry-run"], runner=runner, now=now)
        self.assertEqual(code, 0)
        self.assertIn("Heartbeat: Lease-Until 2026-12-18T22:00:00Z", out)
        self.assertEqual(runner.calls, [])

        code, _, _ = run_cli(["heartbeat", "99", "--ttl-hours", "6"], runner=runner, now=now)
        self.assertEqual(code, 0)
        self.assertEqual(
            runner.calls[0],
            ["gh", "issue", "comment", "99", "--body", "Heartbeat: Lease-Until 2026-12-18T22:00:00Z"],
        )

        runner_rel = FakeRunner(lambda cmd: coord.CmdResult(0, ""))
        code, out, _ = run_cli(["release", "99", "--reason", "PR merged", "--dry-run"], runner=runner_rel)
        self.assertEqual(code, 0)
        self.assertIn("Release: PR merged", out)
        self.assertEqual(runner_rel.calls, [])

        code, _, _ = run_cli(["release", "99", "--reason", "PR merged"], runner=runner_rel)
        self.assertEqual(code, 0)
        self.assertEqual(
            runner_rel.calls,
            [
                ["gh", "issue", "comment", "99", "--body", "Release: PR merged"],
                ["gh", "issue", "edit", "99", "--remove-label", "status:claimed"],
            ],
        )

    def test_cleanup_dry_run_and_apply(self):
        wt_porcelain = (
            "worktree /repo\nHEAD 111\nbranch refs/heads/dev\n\n"
            "worktree /repo-wt/10-merged\nHEAD 222\nbranch refs/heads/fw/10-merged\n"
        )

        def handler(cmd: list[str]) -> coord.CmdResult:
            if cmd[:3] == ["git", "worktree", "list"]:
                return coord.CmdResult(0, wt_porcelain)
            if cmd[:2] == ["git", "for-each-ref"]:
                return coord.CmdResult(0, "dev\nfw/10-merged\nfw/30-active\nworktree-agent-old\n")
            if cmd[:3] == ["git", "branch", "--merged"]:
                return coord.CmdResult(0, "* dev\n+ fw/10-merged\n")
            if cmd[:3] == ["gh", "issue", "list"]:
                return coord.CmdResult(0, "[]")
            if cmd[:3] == ["git", "worktree", "remove"]:
                return coord.CmdResult(0, "")
            if cmd[:2] == ["git", "branch"] and cmd[2] in ("-d", "-D"):
                return coord.CmdResult(0, "")
            return coord.CmdResult(1, "", f"unexpected: {cmd}")

        # Default is dry-run: lists candidates without deleting anything.
        dry_runner = FakeRunner(handler)
        code, out, err = run_cli(["cleanup"], runner=dry_runner)
        self.assertEqual(code, 0, err)
        self.assertIn("/repo-wt/10-merged", out)
        self.assertIn("worktree-agent-old", out)
        self.assertIn("Dry-run only", out)
        self.assertFalse(any(c[:3] == ["git", "worktree", "remove"] for c in dry_runner.calls))
        self.assertFalse(any(len(c) >= 3 and c[:2] == ["git", "branch"] and c[2] in ("-d", "-D") for c in dry_runner.calls))

        # --apply removes stale worktree first, then deletes merged (-d) and orphaned (-D) branches.
        apply_runner = FakeRunner(handler)
        code, out, err = run_cli(["cleanup", "--apply"], runner=apply_runner)
        self.assertEqual(code, 0, err)
        self.assertIn(["git", "worktree", "remove", "/repo-wt/10-merged"], apply_runner.calls)
        self.assertIn(["git", "branch", "-d", "fw/10-merged"], apply_runner.calls)
        self.assertIn(["git", "branch", "-D", "worktree-agent-old"], apply_runner.calls)
        # Ensure active branch was never touched
        self.assertFalse(any("fw/30-active" in c for c in apply_runner.calls))


if __name__ == "__main__":
    unittest.main()
