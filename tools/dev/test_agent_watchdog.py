# SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
# SPDX-License-Identifier: MIT
"""Unit and integration tests for tools/dev/agent_watchdog.py."""

from __future__ import annotations

import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

# Allow running via `python3 -m unittest discover -s tools/dev -p 'test_*.py'`
# regardless of whether tools/dev is on sys.path.
TOOLS_DEV = Path(__file__).resolve().parent
if str(TOOLS_DEV) not in sys.path:
    sys.path.insert(0, str(TOOLS_DEV))

import agent_watchdog as wd  # noqa: E402


class TestUsageLimitDetectionAndParsing(unittest.TestCase):
    def test_detect_usage_limit_matches_common_messages(self) -> None:
        samples = [
            "Claude AI usage limit reached|1766078400",
            "Error: You have hit your limit. Resets 4pm (UTC)",
            "HTTP 429: Rate limit exceeded, retry in 15m",
            "API quota exceeded for this billing window",
            "Request blocked: limit reached; resets at 16:00 UTC",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertIsNotNone(wd.detect_usage_limit(text))

    def test_detect_usage_limit_non_limit_returns_none(self) -> None:
        normal_outputs = [
            "Compiling firmware/app/ptt.c...\nAll 24 tests passed.\n",
            "Checking git status...\nNothing to commit, working tree clean.\n",
            "Max retry count configured to 3.\n",
        ]
        for text in normal_outputs:
            with self.subTest(text=text):
                self.assertIsNone(wd.detect_usage_limit(text))

    def test_detect_usage_limit_custom_regex_overrides_defaults(self) -> None:
        self.assertIsNone(
            wd.detect_usage_limit("Rate limit exceeded", patterns=[r"CUSTOM_THROTTLE"])
        )
        self.assertIsNotNone(
            wd.detect_usage_limit("ERR: CUSTOM_THROTTLE active", patterns=[r"CUSTOM_THROTTLE"])
        )

    def test_parse_reset_pipe_epoch_future_and_past(self) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        target_epoch = int(now.timestamp()) + 1200
        text = f"Agent usage limit reached|{target_epoch}"
        wait = wd.parse_reset_wait_seconds(text, now=now, safety_pad_seconds=5.0)
        self.assertEqual(wait, 1205.0)

        past_epoch = int(now.timestamp()) - 60
        self.assertIsNone(
            wd.parse_reset_wait_seconds(f"usage limit|{past_epoch}", now=now, safety_pad_seconds=5.0)
        )

    def test_parse_reset_iso8601_utc_and_offset(self) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        wait_z = wd.parse_reset_wait_seconds(
            "Quota reached. Resets at 2026-12-18T18:30:00Z.",
            now=now,
            safety_pad_seconds=5.0,
        )
        self.assertEqual(wait_z, 5405.0)

        # 13:30-05:00 == 18:30 UTC -> 5400s + 5s pad
        wait_offset = wd.parse_reset_wait_seconds(
            "Limit resets 2026-12-18T13:30:00-05:00",
            now=now,
            safety_pad_seconds=5.0,
        )
        self.assertEqual(wait_offset, 5405.0)

        # Past ISO timestamp rejected cleanly
        self.assertIsNone(
            wd.parse_reset_wait_seconds(
                "2026-12-18T16:00:00Z limit hit",
                now=now,
                safety_pad_seconds=5.0,
            )
        )

    def test_parse_reset_relative_duration(self) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        cases = [
            ("Usage limit hit; resets in 2h 15m.", 2 * 3600 + 15 * 60 + 5.0),
            ("Rate limit: try again in 45m", 45 * 60 + 5.0),
            ("Please retry in 90 seconds", 95.0),
            ("Quota resets in 1 hour 5 minutes 10 seconds", 3915.0),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(
                    wd.parse_reset_wait_seconds(text, now=now, safety_pad_seconds=5.0),
                    expected,
                )

    def test_parse_reset_wall_clock_same_day_and_midnight_wrap(self) -> None:
        now_afternoon = datetime(2026, 12, 18, 14, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(
            wd.parse_reset_wait_seconds(
                "You hit your limit. resets 4pm (UTC)",
                now=now_afternoon,
                safety_pad_seconds=5.0,
            ),
            7205.0,
        )
        self.assertEqual(
            wd.parse_reset_wait_seconds(
                "Resets at 4:30 PM UTC",
                now=now_afternoon,
                safety_pad_seconds=5.0,
            ),
            9005.0,
        )
        self.assertEqual(
            wd.parse_reset_wait_seconds(
                "Limit resets 16:00 UTC",
                now=now_afternoon,
                safety_pad_seconds=5.0,
            ),
            7205.0,
        )

        # Midnight wrap: 22:00 UTC -> 4pm (UTC) next day = 18 hours
        now_late = datetime(2026, 12, 18, 22, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(
            wd.parse_reset_wait_seconds(
                "Hit limit, resets 4pm (UTC)",
                now=now_late,
                safety_pad_seconds=5.0,
            ),
            18 * 3600 + 5.0,
        )

        # Past-midnight wrap: 23:30 UTC -> 1:00am UTC = 1.5 hours
        now_near_midnight = datetime(2026, 12, 18, 23, 30, 0, tzinfo=timezone.utc)
        self.assertEqual(
            wd.parse_reset_wait_seconds(
                "resets at 1:00am (UTC)",
                now=now_near_midnight,
                safety_pad_seconds=5.0,
            ),
            5405.0,
        )

    def test_parse_reset_non_limit_or_missing_time_returns_none(self) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        self.assertIsNone(wd.parse_reset_wait_seconds("All tests passed!", now=now))
        self.assertIsNone(
            wd.parse_reset_wait_seconds("Usage limit reached, please try later.", now=now)
        )

    def test_parse_reset_ignores_bare_in_duration_from_test_output(self) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        text = "Ran 23 tests in 2.372s\nError: Rate limit exceeded\n"
        self.assertIsNone(wd.parse_reset_wait_seconds(text, now=now, safety_pad_seconds=5.0))

    def test_parse_reset_prefers_window_around_last_limit_match_over_earlier_timestamp(
        self,
    ) -> None:
        now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
        text = (
            "Lease-Until: 2026-12-18T21:00:00Z\n"
            "Running task...\n"
            "Error: Rate limit exceeded. Resets at 17:30 UTC\n"
        )
        # 17:30 UTC is 1800s from 17:00 UTC (+ 5s pad = 1805.0), NOT 21:00 UTC (14405.0).
        self.assertEqual(
            wd.parse_reset_wait_seconds(text, now=now, safety_pad_seconds=5.0),
            1805.0,
        )

    def test_parse_reset_invalid_timezone_keys_do_not_raise(self) -> None:
        now = datetime(2026, 12, 18, 14, 0, 0, tzinfo=timezone.utc)
        for bad_text in (
            "resets 4pm ( )",
            "resets 4pm (..)",
            "resets 4pm (/bad/tz)",
        ):
            with self.subTest(bad_text=bad_text):
                self.assertIsNone(
                    wd.parse_reset_wait_seconds(bad_text, now=now, safety_pad_seconds=5.0)
                )

    def test_parse_reset_dst_fallback_fold_one(self) -> None:
        # 2026-11-01 is US DST fall-back day (2:00 AM EDT -> 1:00 AM EST).
        # 01:15 EST (fold=1) is 06:15 UTC; 01:30 EST (fold=1) is 06:30 UTC (900s later).
        ny = ZoneInfo("America/New_York")
        now_est = datetime(2026, 11, 1, 1, 15, 0, tzinfo=ny, fold=1)
        wait = wd.parse_reset_wait_seconds(
            "You hit your limit. resets 1:30am (America/New_York)",
            now=now_est,
            safety_pad_seconds=5.0,
        )
        self.assertEqual(wait, 905.0)


class TestExponentialBackoff(unittest.TestCase):
    def test_default_backoff_progression(self) -> None:
        actual = [
            wd.compute_backoff_seconds(hit, initial_seconds=3600.0, max_seconds=18000.0)
            for hit in range(1, 6)
        ]
        self.assertEqual(actual, [3600.0, 7200.0, 14400.0, 18000.0, 18000.0])

    def test_custom_backoff_bounds(self) -> None:
        actual = [
            wd.compute_backoff_seconds(hit, initial_seconds=60.0, max_seconds=200.0)
            for hit in range(1, 5)
        ]
        self.assertEqual(actual, [60.0, 120.0, 200.0, 200.0])


class TestSupervisionFlows(unittest.TestCase):
    def _make_config(self, tmpdir: Path, **overrides: object) -> wd.WatchdogConfig:
        params: dict[str, object] = {
            "cmd": [sys.executable, "-c", "print('ok')"],
            "resume_cmd": None,
            "limit_regexes": list(wd.DEFAULT_LIMIT_PATTERNS),
            "idle_seconds": 0.25,
            "max_restarts": 3,
            "max_limit_retries": 10,
            "backoff_initial_seconds": 3600.0,
            "backoff_max_seconds": 18000.0,
            "reset_safety_pad_seconds": 5.0,
            "kill_grace_seconds": 0.2,
            "poll_interval_seconds": 0.05,
            "workdir": tmpdir,
            "log_file": tmpdir / ".agent-watchdog.log",
        }
        params.update(overrides)
        return wd.WatchdogConfig(**params)  # type: ignore[arg-type]

    def test_clean_exit_returns_zero_without_restarting(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            marker = tmp / "runs.txt"
            script = (
                "from pathlib import Path; "
                f"p = Path({str(marker)!r}); "
                "p.write_text(p.read_text() + 'run\\n' if p.exists() else 'run\\n'); "
                "print('clean done')"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", script],
                resume_cmd=[sys.executable, "-c", "raise SystemExit(99)"],
            )
            out_buf = io.BytesIO()
            err_buf = io.BytesIO()
            rc = wd.run_watchdog(cfg, stdout=out_buf, stderr=err_buf)
            self.assertEqual(rc, 0)
            self.assertEqual(marker.read_text().splitlines(), ["run"])
            self.assertIn(b"clean done", out_buf.getvalue())
            self.assertFalse(cfg.log_file.exists())

    def test_crash_restarts_up_to_max_and_returns_child_code(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            marker = tmp / "invocations.txt"
            init_script = (
                "from pathlib import Path; "
                f"p = Path({str(marker)!r}); "
                "p.open('a').write('init\\n'); "
                "raise SystemExit(42)"
            )
            resume_script = (
                "from pathlib import Path; "
                f"p = Path({str(marker)!r}); "
                "p.open('a').write('resume\\n'); "
                "raise SystemExit(42)"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", init_script],
                resume_cmd=[sys.executable, "-c", resume_script],
                max_restarts=2,
            )
            rc = wd.run_watchdog(cfg, stdout=io.BytesIO(), stderr=io.BytesIO())
            self.assertEqual(rc, 42)
            self.assertEqual(marker.read_text().splitlines(), ["init", "resume", "resume"])
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=crash attempt=1/2", log_text)
            self.assertIn("event=restart reason=crash attempt=2/2", log_text)
            self.assertIn("event=abort reason=crash", log_text)

    def test_hang_sigterm_resume_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            hang_script = "import time, sys; print('starting', flush=True); time.sleep(30)"
            resume_script = "print('resumed ok', flush=True)"
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", hang_script],
                resume_cmd=[sys.executable, "-c", resume_script],
                idle_seconds=0.15,
                kill_grace_seconds=0.2,
                max_restarts=2,
            )
            out_buf = io.BytesIO()
            rc = wd.run_watchdog(cfg, stdout=out_buf, stderr=io.BytesIO())
            self.assertEqual(rc, 0)
            self.assertIn(b"resumed ok", out_buf.getvalue())
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=hang attempt=1/2", log_text)

    def test_hang_trapping_sigterm_uses_sigkill_and_enforces_max_restarts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            marker = tmp / "hang_runs.txt"
            trap_script = (
                "import signal, time\n"
                "from pathlib import Path\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                f"Path({str(marker)!r}).open('a').write('hung\\n')\n"
                "print('sig_ign_armed', flush=True)\n"
                "time.sleep(30)\n"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", trap_script],
                resume_cmd=[sys.executable, "-c", trap_script],
                idle_seconds=0.15,
                kill_grace_seconds=0.15,
                max_restarts=1,
            )
            rc = wd.run_watchdog(cfg, stdout=io.BytesIO(), stderr=io.BytesIO())
            self.assertNotEqual(rc, 0)
            self.assertEqual(marker.read_text().splitlines(), ["hung", "hung"])
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=hang attempt=1/1", log_text)
            self.assertIn("sigkill", log_text)
            self.assertIn("event=abort reason=hang", log_text)

    def test_workdir_progress_prevents_false_hang_in_git_and_plain_dir(self) -> None:
        for use_git in (False, True):
            with self.subTest(use_git=use_git), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                if use_git:
                    subprocess.run(
                        ["git", "init", "-q"],
                        cwd=tmp,
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    (tmp / "tracked.txt").write_text("v0\n")
                    subprocess.run(
                        ["git", "add", "tracked.txt"],
                        cwd=tmp,
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    subprocess.run(
                        [
                            "git",
                            "-c",
                            "user.name=Test",
                            "-c",
                            "user.email=test@example.com",
                            "commit",
                            "-q",
                            "-m",
                            "init",
                        ],
                        cwd=tmp,
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )

                # Silent stdout/stderr for ~0.36s while idle_seconds is 0.18s,
                # modifying a workdir file every 0.06s so progress is detected.
                work_file = tmp / "tracked.txt"
                silent_worker = (
                    "import time\n"
                    "from pathlib import Path\n"
                    f"p = Path({str(work_file)!r})\n"
                    "for i in range(6):\n"
                    "    p.write_text(f'step-{i}\\n')\n"
                    "    time.sleep(0.06)\n"
                )
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", silent_worker],
                    idle_seconds=0.18,
                    poll_interval_seconds=0.03,
                    max_restarts=1,
                )
                rc = wd.run_watchdog(cfg, stdout=io.BytesIO(), stderr=io.BytesIO())
                self.assertEqual(rc, 0)
                self.assertFalse(cfg.log_file.exists())

    def test_usage_limit_parsed_sleep_and_resume_flow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fixed_now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
            target_epoch = int(fixed_now.timestamp()) + 900
            init_script = (
                f"import sys; print('Usage limit reached|{target_epoch}', file=sys.stderr); "
                "raise SystemExit(1)"
            )
            resume_script = "print('resumed after limit')"
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", init_script],
                resume_cmd=[sys.executable, "-c", resume_script],
                reset_safety_pad_seconds=5.0,
            )
            out_buf = io.BytesIO()
            rc = wd.run_watchdog(
                cfg,
                sleep_fn=sleeps.append,
                clock_fn=lambda: fixed_now,
                stdout=out_buf,
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            self.assertEqual(sleeps, [905.0])
            self.assertIn(b"resumed after limit", out_buf.getvalue())
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=usage-limit", log_text)
            self.assertIn("sleep_seconds=905", log_text)

    def test_usage_limit_with_zero_exit_code_still_sleeps_and_resumes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fixed_now = datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc)
            init_script = "print('You have hit your limit. Resets in 10m')"
            resume_script = "print('finished cleanly')"
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", init_script],
                resume_cmd=[sys.executable, "-c", resume_script],
                reset_safety_pad_seconds=5.0,
            )
            rc = wd.run_watchdog(
                cfg,
                sleep_fn=sleeps.append,
                clock_fn=lambda: fixed_now,
                stdout=io.BytesIO(),
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            self.assertEqual(sleeps, [605.0])

    def test_usage_limit_backoff_doubles_and_resets_after_workdir_progress(self) -> None:
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as state_td:
            tmp = Path(td)
            progress_file = tmp / "progress.txt"
            # Runs 1 & 2: no workdir progress (counter is stored outside workdir)
            counter = Path(state_td) / "count.txt"
            script = (
                "from pathlib import Path\n"
                f"c = Path({str(counter)!r})\n"
                f"pf = Path({str(progress_file)!r})\n"
                "n = int(c.read_text()) + 1 if c.exists() else 1\n"
                "c.write_text(str(n))\n"
                "if n in (1, 2):\n"
                "    print('Rate limit exceeded')\n"
                "    raise SystemExit(1)\n"
                "if n == 3:\n"
                "    pf.write_text('made progress')\n"
                "    print('Rate limit exceeded')\n"
                "    raise SystemExit(1)\n"
                "print('done')\n"
            )
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", script],
                resume_cmd=[sys.executable, "-c", script],
                backoff_initial_seconds=3600.0,
                backoff_max_seconds=18000.0,
            )
            rc = wd.run_watchdog(
                cfg,
                sleep_fn=sleeps.append,
                clock_fn=lambda: datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc),
                stdout=io.BytesIO(),
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            # Run 1 -> 3600s, Run 2 (no progress) -> 7200s,
            # Run 3 (workdir progressed!) -> backoff resets to 3600s.
            self.assertEqual(sleeps, [3600.0, 7200.0, 3600.0])

    def test_usage_limit_enforces_max_limit_retries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            limit_script = "print('Rate limit exceeded'); raise SystemExit(1)"
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", limit_script],
                max_limit_retries=2,
                backoff_initial_seconds=3600.0,
                backoff_max_seconds=18000.0,
            )
            rc = wd.run_watchdog(
                cfg,
                sleep_fn=sleeps.append,
                clock_fn=lambda: datetime(2026, 12, 18, 17, 0, 0, tzinfo=timezone.utc),
                stdout=io.BytesIO(),
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 1)
            self.assertEqual(sleeps, [3600.0, 7200.0])
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=usage-limit attempt=1/2", log_text)
            self.assertIn("event=restart reason=usage-limit attempt=2/2", log_text)
            self.assertIn("event=abort reason=usage-limit attempt=2/2", log_text)

    def test_exit_zero_mentioning_rate_limit_earlier_does_not_false_trigger(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            script = (
                "print('Discussing rate limit handling in docs/spec.md')\n"
                "for i in range(15):\n"
                "    print(f'step {i}: OK')\n"
                "print('All checks passed.')\n"
            )
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", script],
                resume_cmd=[sys.executable, "-c", "raise SystemExit(99)"],
            )
            rc = wd.run_watchdog(
                cfg,
                sleep_fn=sleeps.append,
                stdout=io.BytesIO(),
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            self.assertEqual(sleeps, [])
            self.assertFalse(cfg.log_file.exists())

    def test_workdir_progress_detected_in_git_subdirectory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subdir = repo / "nested" / "sub"
            subdir.mkdir(parents=True)
            subprocess.run(
                ["git", "init", "-q"],
                cwd=repo,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            work_file = subdir / "work.txt"
            work_file.write_text("v0\n")
            subprocess.run(
                ["git", "add", "."],
                cwd=repo,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.com",
                    "commit",
                    "-q",
                    "-m",
                    "init",
                ],
                cwd=repo,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

            snap_before = wd.snapshot_workdir(subdir)
            work_file.write_text("v1-updated\n")
            snap_after = wd.snapshot_workdir(subdir)
            self.assertTrue(snap_before.is_git)
            self.assertTrue(snap_after.is_git)
            self.assertNotEqual(snap_before, snap_after)
            self.assertGreater(snap_after.file_count, 0)

    def test_snapshot_workdir_handles_git_timeout_and_symlink_loop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "a.txt").write_text("hello")
            # Create a symlink loop to verify Path.resolve() RuntimeError handling
            os.symlink(tmp / "loop_b", tmp / "loop_a")
            os.symlink(tmp / "loop_a", tmp / "loop_b")

            # First git call succeeds (inside work-tree), second times out
            ok_inside = subprocess.CompletedProcess(
                args=["git"], returncode=0, stdout="true\n", stderr=""
            )
            with mock.patch.object(
                wd.subprocess,
                "run",
                side_effect=[ok_inside, subprocess.TimeoutExpired(cmd=["git"], timeout=5)],
            ):
                snap = wd.snapshot_workdir(tmp, ignore_paths=(tmp / "loop_a",))
            self.assertFalse(snap.is_git)
            self.assertGreaterEqual(snap.file_count, 1)

    def test_non_sigint_exception_terminates_and_reaps_child_group(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pid_file = tmp / "child.pid"
            child_script = (
                "import os, time\n"
                "from pathlib import Path\n"
                f"Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
                "print('ready', flush=True)\n"
                "time.sleep(30)\n"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", child_script],
                idle_seconds=5.0,
                kill_grace_seconds=0.2,
            )

            class ExplodingStream(io.BytesIO):
                def write(self, b: bytes) -> int:  # type: ignore[override]
                    raise BrokenPipeError("simulated broken pipe")

            with self.assertRaises(BrokenPipeError):
                wd.run_single_attempt(cfg.cmd, cfg, stdout=ExplodingStream(), stderr=io.BytesIO())

            child_pid = int(pid_file.read_text().strip())
            # Process should already be terminated and reaped (ESRCH on kill(pid, 0))
            with self.assertRaises(ProcessLookupError):
                os.kill(child_pid, 0)

    def test_terminate_process_group_reaps_exited_child_on_process_lookup_error(self) -> None:
        proc = subprocess.Popen(
            [sys.executable, "-c", "pass"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        # Wait briefly so OS marks it exited, while Popen hasn't polled it yet.
        # Patch proc.poll() to return None to exercise the race where the child
        # exits between poll() and os.getpgid(), ensuring wait() still reaps it.
        time.sleep(0.05)
        with mock.patch.object(proc, "poll", return_value=None), mock.patch.object(
            wd.os, "getpgid", side_effect=ProcessLookupError
        ):
            killed = wd.terminate_process_group(proc, grace_seconds=0.1)
        self.assertFalse(killed)
        self.assertIsNotNone(proc.returncode)

    def test_sigterm_to_watchdog_terminates_child_process_group(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pid_file = tmp / "child.pid"
            child_script = (
                "import os, time\n"
                "from pathlib import Path\n"
                f"Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
                "print('child_up', flush=True)\n"
                "time.sleep(30)\n"
            )
            watchdog_proc = subprocess.Popen(
                [
                    sys.executable,
                    str(TOOLS_DEV / "agent_watchdog.py"),
                    "--workdir",
                    str(tmp),
                    "--idle-seconds",
                    "10",
                    "--kill-grace-seconds",
                    "0.2",
                    "--",
                    sys.executable,
                    "-c",
                    child_script,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                assert watchdog_proc.stdout is not None
                line = watchdog_proc.stdout.readline()
                self.assertIn(b"child_up", line)
                child_pid = int(pid_file.read_text().strip())

                watchdog_proc.send_signal(signal.SIGTERM)
                rc = watchdog_proc.wait(timeout=3.0)
                self.assertEqual(rc, 128 + signal.SIGTERM)

                # Child must be dead after watchdog exits on SIGTERM
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            finally:
                if watchdog_proc.poll() is None:
                    watchdog_proc.kill()
                    watchdog_proc.wait(timeout=2.0)
                if watchdog_proc.stdout is not None:
                    watchdog_proc.stdout.close()
                if watchdog_proc.stderr is not None:
                    watchdog_proc.stderr.close()


class TestConfigAndCli(unittest.TestCase):
    def test_json_config_loading_and_cli_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg_path = tmp / "watchdog.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "cmd": ["agent", "--task", "alpha"],
                        "resume_cmd": ["agent", "--resume"],
                        "idle_minutes": 20,
                        "max_restarts": 4,
                        "max_limit_retries": 8,
                        "backoff_initial_seconds": 1800,
                        "backoff_max_seconds": 7200,
                        "kill_grace_seconds": 15,
                        "limit_regexes": ["CUSTOM_LIMIT"],
                        "workdir": str(tmp),
                        "log_file": "custom.log",
                    }
                )
            )
            cfg = wd.resolve_config(
                [
                    "--config",
                    str(cfg_path),
                    "--max-restarts",
                    "6",
                    "--idle-seconds",
                    "12.5",
                    "--backoff-initial-seconds",
                    "120",
                ]
            )
            self.assertEqual(cfg.cmd, ["agent", "--task", "alpha"])
            self.assertEqual(cfg.resume_cmd, ["agent", "--resume"])
            self.assertEqual(cfg.idle_seconds, 12.5)
            self.assertEqual(cfg.max_restarts, 6)
            self.assertEqual(cfg.max_limit_retries, 8)
            self.assertEqual(cfg.backoff_initial_seconds, 120.0)
            self.assertEqual(cfg.backoff_max_seconds, 7200.0)
            self.assertEqual(cfg.kill_grace_seconds, 15.0)
            self.assertEqual(cfg.limit_regexes, ["CUSTOM_LIMIT"])
            self.assertEqual(cfg.workdir, tmp)
            self.assertEqual(cfg.resolved_log_file, tmp / "custom.log")

    def test_relative_workdir_does_not_double_prefix_log_file(self) -> None:
        cfg = wd.resolve_config(
            [
                "--workdir",
                "sub/dir",
                "--log-file",
                "custom.log",
                "--",
                "echo",
                "hi",
            ]
        )
        self.assertEqual(cfg.workdir, Path("sub/dir"))
        self.assertEqual(cfg.resolved_log_file, Path("sub/dir/custom.log"))

        cfg_default_log = wd.resolve_config(["--workdir", "sub/dir", "--", "echo", "hi"])
        self.assertEqual(
            cfg_default_log.resolved_log_file,
            Path("sub/dir/.agent-watchdog.log"),
        )

    def test_invalid_limit_regex_rejected_cleanly(self) -> None:
        with self.assertRaises(ValueError):
            wd.resolve_config(["--limit-regex", "[unclosed", "--", "echo", "hi"])
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            rc = wd.main(["--limit-regex", "[unclosed", "--", "echo", "hi"])
        self.assertEqual(rc, 2)
        self.assertIn("invalid limit regex", err.getvalue().lower())

    def test_positional_command_after_double_dash_and_resume_fallback(self) -> None:
        cfg = wd.resolve_config(["--idle", "10", "--", "my-agent", "--flag", "value"])
        self.assertEqual(cfg.cmd, ["my-agent", "--flag", "value"])
        self.assertEqual(cfg.effective_resume_cmd, ["my-agent", "--flag", "value"])
        self.assertEqual(cfg.idle_seconds, 600.0)
        self.assertEqual(cfg.max_restarts, 3)

    def test_cmd_flag_and_unknown_config_key_rejection(self) -> None:
        cfg = wd.resolve_config(
            ["--cmd", "my-agent --run", "--resume-cmd", "my-agent --continue"]
        )
        self.assertEqual(cfg.cmd, ["my-agent", "--run"])
        self.assertEqual(cfg.resume_cmd, ["my-agent", "--continue"])

        with tempfile.TemporaryDirectory() as td:
            bad_cfg = Path(td) / "bad.json"
            bad_cfg.write_text(json.dumps({"cmd": ["echo", "hi"], "bogus_key": 1}))
            with self.assertRaises(ValueError):
                wd.resolve_config(["--config", str(bad_cfg)])

    def test_main_runs_command_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rc = wd.main(
                [
                    "--workdir",
                    td,
                    "--idle-seconds",
                    "5",
                    "--",
                    sys.executable,
                    "-c",
                    "pass",
                ]
            )
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
