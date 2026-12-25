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
            "running rate limit tests\n",
            "fix rate limit handler\n",
            "checking rate limit docs\n",
            "Updated usage limit documentation in docs/spec.md\n",
            'File "app.py", line 429, in handle_request\nAssertionError: boom\n',
            "AssertionError: PTT watchdog resets in 5s\n",
            "GET /repos 429 Too Many Requests (retried, ok)\n",
        ]
        for text in normal_outputs:
            with self.subTest(text=text):
                self.assertIsNone(wd.detect_usage_limit(text))

    def test_detect_usage_limit_matches_real_cli_messages(self) -> None:
        samples = [
            "You've hit your limit · resets 3pm (America/Chicago)",
            "Error 429 Too Many Requests",
            "Error: 429 Too Many Requests",
            "rate limit exceeded",
            "API rate-limited, please retry later",
            "5-hour limit reached",
            "You hit your 5-hour limit",
            "You have exceeded your per-minute rate limit",
            '{"type":"error","error":{"type":"rate_limit_error","message":"throttled"}}',
            '{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}',
            "Out of credits for current billing period",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertIsNotNone(wd.detect_usage_limit(text))

    def test_exit_zero_patterns_are_strict_and_exclude_429_and_too_many_requests(self) -> None:
        self.assertIsNot(wd.DEFAULT_EXIT_ZERO_LIMIT_PATTERNS, wd.DEFAULT_LIMIT_PATTERNS)
        for text in (
            "GET /repos 429 Too Many Requests (retried, ok)",
            "Error: 429 Too Many Requests",
            '{"error": {"code": 429}}',
        ):
            with self.subTest(text=text):
                self.assertIsNone(
                    wd.detect_usage_limit(text, patterns=wd.DEFAULT_EXIT_ZERO_LIMIT_PATTERNS)
                )
        for text in (
            "You've hit your limit · resets 3pm (America/Chicago)",
            "Usage limit reached",
            '{"type":"error","error":{"type":"rate_limit_error"}}',
            "RESOURCE_EXHAUSTED",
        ):
            with self.subTest(text=text):
                self.assertIsNotNone(
                    wd.detect_usage_limit(text, patterns=wd.DEFAULT_EXIT_ZERO_LIMIT_PATTERNS)
                )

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
            "resets 4pm (America)",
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

    def test_parse_reset_no_tz_defaults_to_local_timezone_not_utc(self) -> None:
        # 18:00 UTC on 2026-07-15 is 13:00 CDT (UTC-5) in America/Chicago.
        # "resets 3pm" with no explicit timezone must mean 15:00 local (2h = 7200s + 5s pad),
        # NOT 15:00 UTC next day (21h = 75605s)!
        prev_tz = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/Chicago"
            if hasattr(time, "tzset"):
                time.tzset()
            now_utc = datetime(2026, 7, 15, 18, 0, 0, tzinfo=timezone.utc)
            wait = wd.parse_reset_wait_seconds(
                "You've hit your limit. resets 3pm",
                now=now_utc,
                safety_pad_seconds=5.0,
            )
            self.assertEqual(wait, 7205.0)

            # Winter (CST, UTC-6): 19:00 UTC == 13:00 CST -> resets 3pm == 2h + 5s pad
            now_winter_utc = datetime(2026, 12, 18, 19, 0, 0, tzinfo=timezone.utc)
            wait_winter = wd.parse_reset_wait_seconds(
                "You've hit your limit. resets 3pm",
                now=now_winter_utc,
                safety_pad_seconds=5.0,
            )
            self.assertEqual(wait_winter, 7205.0)
        finally:
            if prev_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = prev_tz
            if hasattr(time, "tzset"):
                time.tzset()

    def test_parse_reset_default_tz_parameter_overrides_local(self) -> None:
        # 18:00 UTC on 2026-07-15 is 13:00 CDT in America/Chicago -> 3pm is 2h away.
        now_utc = datetime(2026, 7, 15, 18, 0, 0, tzinfo=timezone.utc)
        wait_chicago = wd.parse_reset_wait_seconds(
            "You've hit your limit. resets 3pm",
            now=now_utc,
            safety_pad_seconds=5.0,
            default_tz=ZoneInfo("America/Chicago"),
        )
        self.assertEqual(wait_chicago, 7205.0)

        # Same instant with explicit UTC default_tz -> 3pm UTC is next day (21h away).
        wait_utc = wd.parse_reset_wait_seconds(
            "You've hit your limit. resets 3pm",
            now=now_utc,
            safety_pad_seconds=5.0,
            default_tz=ZoneInfo("UTC"),
        )
        self.assertEqual(wait_utc, 21 * 3600 + 5.0)

    def test_parse_reset_local_tz_dst_transition_fall_back(self) -> None:
        prev_tz = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/Chicago"
            if hasattr(time, "tzset"):
                time.tzset()

            # 2026-10-31 23:00 CDT == 2026-11-01 04:00 UTC.
            # Crossing fall-back DST, 2026-11-01 03:00 CST == 09:00 UTC (5.0h, NOT 4.0h).
            ref_before_dst = datetime(2026, 11, 1, 4, 0, 0, tzinfo=timezone.utc)
            wait_3am = wd.parse_reset_wait_seconds(
                "You've hit your limit. resets 3am",
                now=ref_before_dst,
                safety_pad_seconds=5.0,
            )
            self.assertEqual(wait_3am, 5.0 * 3600 + 5.0)

            # 2026-11-01 01:45 CDT == 06:45 UTC.
            # 01:30 CST (fold=1) == 07:30 UTC (0.75h later, NOT next day).
            ref_in_fold0 = datetime(2026, 11, 1, 6, 45, 0, tzinfo=timezone.utc)
            wait_fold1 = wd.parse_reset_wait_seconds(
                "You've hit your limit. resets 1:30am",
                now=ref_in_fold0,
                safety_pad_seconds=5.0,
            )
            self.assertEqual(wait_fold1, 0.75 * 3600 + 5.0)
        finally:
            if prev_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = prev_tz
            if hasattr(time, "tzset"):
                time.tzset()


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
            "idle_seconds": 1.0,
            "max_restarts": 3,
            "max_limit_retries": 10,
            "backoff_initial_seconds": 3600.0,
            "backoff_max_seconds": 18000.0,
            "reset_safety_pad_seconds": 5.0,
            "kill_grace_seconds": 0.5,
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
                idle_seconds=10.0,
                kill_grace_seconds=50.0,
                poll_interval_seconds=0.05,
                max_restarts=2,
            )
            out_buf = io.BytesIO()
            clock = [0.0]

            def fake_monotonic() -> float:
                # Freeze clock until the hanging child is up, then advance fast
                # enough to trigger idle timeout without risking false SIGKILL.
                if b"starting" in out_buf.getvalue() and not cfg.log_file.exists():
                    clock[0] += 2.0
                return clock[0]

            rc = wd.run_watchdog(
                cfg,
                monotonic_fn=fake_monotonic,
                stdout=out_buf,
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            self.assertIn(b"resumed ok", out_buf.getvalue())
            log_text = cfg.log_file.read_text()
            self.assertIn("event=restart reason=hang attempt=1/2", log_text)
            self.assertIn("signal=sigterm", log_text)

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
                idle_seconds=10.0,
                kill_grace_seconds=6.0,
                poll_interval_seconds=0.05,
                max_restarts=1,
            )
            out_buf = io.BytesIO()
            clock = [0.0]

            def fake_monotonic() -> float:
                # Advance synthetic clock only after the current attempt has
                # armed SIG_IGN and before its restart/abort has been logged.
                armed_count = out_buf.getvalue().count(b"sig_ign_armed")
                logged_count = (
                    len(cfg.log_file.read_text().splitlines()) if cfg.log_file.exists() else 0
                )
                if armed_count > logged_count:
                    clock[0] += 2.0
                return clock[0]

            rc = wd.run_watchdog(
                cfg,
                monotonic_fn=fake_monotonic,
                stdout=out_buf,
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 128 + signal.SIGKILL)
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

                # Silent stdout/stderr for ~1.25s while idle_seconds is 1.2s,
                # modifying a workdir file every 0.25s with varying byte length
                # so progress is detected reliably even on coarse-mtime or loaded CI.
                work_file = tmp / "tracked.txt"
                silent_worker = (
                    "import time\n"
                    "from pathlib import Path\n"
                    f"p = Path({str(work_file)!r})\n"
                    "for i in range(5):\n"
                    "    p.write_text(f'step-{i}-' + 'x' * i + '\\n')\n"
                    "    time.sleep(0.25)\n"
                )
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", silent_worker],
                    idle_seconds=1.2,
                    poll_interval_seconds=0.05,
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

    def test_exit_zero_retried_429_log_returns_zero_without_sleep(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            script = "print('GET /repos 429 Too Many Requests (retried, ok)')"
            sleeps: list[float] = []
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", script],
                resume_cmd=[sys.executable, "-c", "raise SystemExit(99)"],
                max_limit_retries=0,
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

    def test_crash_mentioning_rate_limit_in_prose_or_earlier_output_not_misclassified(self) -> None:
        cases = [
            (
                "prose_in_traceback",
                (
                    "print('checking rate limit docs')\n"
                    "print('running rate limit tests')\n"
                    "print('Traceback (most recent call last):')\n"
                    "print('  File \"app.py\", line 429, in run')\n"
                    "print('RuntimeError: fix rate limit handler failed')\n"
                    "raise SystemExit(1)\n"
                ),
            ),
            (
                "firmware_watchdog_reset_assertion",
                (
                    "print('AssertionError: PTT watchdog resets in 5s')\n"
                    "raise SystemExit(1)\n"
                ),
            ),
            (
                "retried_429_log_in_crash_tail",
                (
                    "print('GET /repos 429 Too Many Requests (retried, ok)')\n"
                    "print('Build failed with exit code 1')\n"
                    "raise SystemExit(1)\n"
                ),
            ),
            (
                "limit_more_than_4kib_before_crash",
                (
                    "print('Error: rate limit exceeded')\n"
                    "for i in range(120):\n"
                    "    print(f'build log line {i:03d}: ' + 'x' * 50)\n"
                    "print('Traceback: ValueError: unrelated build failure')\n"
                    "raise SystemExit(1)\n"
                ),
            ),
        ]
        for label, script in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                sleeps: list[float] = []
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", script],
                    max_restarts=0,
                    max_limit_retries=5,
                )
                rc = wd.run_watchdog(
                    cfg,
                    sleep_fn=sleeps.append,
                    stdout=io.BytesIO(),
                    stderr=io.BytesIO(),
                )
                self.assertEqual(rc, 1)
                self.assertEqual(sleeps, [])
                log_text = cfg.log_file.read_text()
                self.assertIn("event=abort reason=crash", log_text)
                self.assertNotIn("reason=usage-limit", log_text)

    def test_crash_with_real_limit_message_at_tail_is_usage_limit(self) -> None:
        samples = [
            "You've hit your limit · resets 3pm (America/Chicago)",
            "Error 429 Too Many Requests",
            "rate limit exceeded",
        ]
        fixed_now = datetime(2026, 7, 15, 18, 0, 0, tzinfo=timezone.utc)
        for msg in samples:
            with self.subTest(msg=msg), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                sleeps: list[float] = []
                script = f"print({msg!r}); raise SystemExit(1)"
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", script],
                    resume_cmd=[sys.executable, "-c", "print('ok')"],
                    max_restarts=0,
                    max_limit_retries=2,
                )
                rc = wd.run_watchdog(
                    cfg,
                    sleep_fn=sleeps.append,
                    clock_fn=lambda: fixed_now,
                    stdout=io.BytesIO(),
                    stderr=io.BytesIO(),
                )
                self.assertEqual(rc, 0)
                self.assertEqual(len(sleeps), 1)
                log_text = cfg.log_file.read_text()
                self.assertIn("event=restart reason=usage-limit", log_text)

    def test_child_killed_by_signal_maps_to_128_plus_signal(self) -> None:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            with self.subTest(sig=sig.name), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                script = f"import os, signal; os.kill(os.getpid(), {int(sig)})"
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", script],
                    max_restarts=0,
                )
                rc = wd.run_watchdog(cfg, stdout=io.BytesIO(), stderr=io.BytesIO())
                self.assertEqual(rc, 128 + int(sig))
                log_text = cfg.log_file.read_text()
                self.assertIn(f"exit_code={128 + int(sig)}", log_text)

    def test_exited_leader_still_kills_surviving_grandchild(self) -> None:
        for leader_rc in (0, 1):
            with self.subTest(leader_rc=leader_rc), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                gc_pid_file = tmp / "grandchild.pid"
                gc_code = (
                    "import os, time\n"
                    "from pathlib import Path\n"
                    f"p = Path({str(gc_pid_file)!r})\n"
                    "tmp_p = p.with_suffix('.tmp')\n"
                    "tmp_p.write_text(str(os.getpid()))\n"
                    "os.replace(tmp_p, p)\n"
                    "time.sleep(30)\n"
                )
                leader_code = (
                    "import subprocess, sys, time\n"
                    "from pathlib import Path\n"
                    f"subprocess.Popen([sys.executable, '-c', {gc_code!r}], "
                    "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                    f"p = Path({str(gc_pid_file)!r})\n"
                    "deadline = time.monotonic() + 10.0\n"
                    "while not p.exists() and time.monotonic() < deadline:\n"
                    "    time.sleep(0.02)\n"
                    f"raise SystemExit({leader_rc})\n"
                )
                cfg = self._make_config(
                    tmp,
                    cmd=[sys.executable, "-c", leader_code],
                    max_restarts=0,
                    kill_grace_seconds=0.5,
                )
                gc_pid: int | None = None
                try:
                    rc = wd.run_watchdog(cfg, stdout=io.BytesIO(), stderr=io.BytesIO())
                    self.assertEqual(rc, leader_rc)
                    gc_pid = int(gc_pid_file.read_text().strip())
                    with self.assertRaises(ProcessLookupError):
                        os.kill(gc_pid, 0)
                finally:
                    if gc_pid is None and gc_pid_file.exists():
                        try:
                            gc_pid = int(gc_pid_file.read_text().strip())
                        except ValueError:
                            gc_pid = None
                    if gc_pid is not None:
                        try:
                            os.kill(gc_pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass

    def test_exited_leader_with_grandchild_inheriting_pipes_does_not_deadlock(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            gc_pid_file = tmp / "grandchild_pipes.pid"
            gc_code = (
                "import os, time\n"
                "from pathlib import Path\n"
                f"p = Path({str(gc_pid_file)!r})\n"
                "tmp_p = p.with_suffix('.tmp')\n"
                "tmp_p.write_text(str(os.getpid()))\n"
                "os.replace(tmp_p, p)\n"
                "time.sleep(30)\n"
            )
            # Note: grandchild inherits stdout/stderr (no DEVNULL)
            leader_code = (
                "import subprocess, sys, time\n"
                "from pathlib import Path\n"
                f"subprocess.Popen([sys.executable, '-c', {gc_code!r}])\n"
                f"p = Path({str(gc_pid_file)!r})\n"
                "deadline = time.monotonic() + 10.0\n"
                "while not p.exists() and time.monotonic() < deadline:\n"
                "    time.sleep(0.02)\n"
                "print('leader_done', flush=True)\n"
                "raise SystemExit(0)\n"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", leader_code],
                idle_seconds=5.0,
                max_restarts=0,
                kill_grace_seconds=0.5,
            )
            out_buf = io.BytesIO()
            gc_pid: int | None = None
            try:
                rc = wd.run_watchdog(cfg, stdout=out_buf, stderr=io.BytesIO())
                self.assertEqual(rc, 0)
                self.assertIn(b"leader_done", out_buf.getvalue())
                gc_pid = int(gc_pid_file.read_text().strip())
                with self.assertRaises(ProcessLookupError):
                    os.kill(gc_pid, 0)
            finally:
                if gc_pid is None and gc_pid_file.exists():
                    try:
                        gc_pid = int(gc_pid_file.read_text().strip())
                    except ValueError:
                        gc_pid = None
                if gc_pid is not None:
                    try:
                        os.kill(gc_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_exited_leader_escalates_sigkill_for_sigterm_ignoring_grandchild(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            gc_pid_file = tmp / "grandchild_sigign.pid"
            gc_code = (
                "import os, signal, time\n"
                "from pathlib import Path\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                f"p = Path({str(gc_pid_file)!r})\n"
                "tmp_p = p.with_suffix('.tmp')\n"
                "tmp_p.write_text(str(os.getpid()))\n"
                "os.replace(tmp_p, p)\n"
                "time.sleep(30)\n"
            )
            leader_code = (
                "import subprocess, sys, time\n"
                "from pathlib import Path\n"
                f"subprocess.Popen([sys.executable, '-c', {gc_code!r}], "
                "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                f"p = Path({str(gc_pid_file)!r})\n"
                "deadline = time.monotonic() + 10.0\n"
                "while not p.exists() and time.monotonic() < deadline:\n"
                "    time.sleep(0.02)\n"
                "raise SystemExit(0)\n"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", leader_code],
                idle_seconds=1000.0,
                kill_grace_seconds=4.0,
                max_restarts=0,
            )
            clock = [0.0]

            def fake_monotonic() -> float:
                if gc_pid_file.exists():
                    clock[0] += 2.0
                return clock[0]

            gc_pid: int | None = None
            try:
                rc = wd.run_watchdog(
                    cfg,
                    monotonic_fn=fake_monotonic,
                    stdout=io.BytesIO(),
                    stderr=io.BytesIO(),
                )
                self.assertEqual(rc, 0)
                gc_pid = int(gc_pid_file.read_text().strip())
                with self.assertRaises(ProcessLookupError):
                    os.kill(gc_pid, 0)
            finally:
                if gc_pid is None and gc_pid_file.exists():
                    try:
                        gc_pid = int(gc_pid_file.read_text().strip())
                    except ValueError:
                        gc_pid = None
                if gc_pid is not None:
                    try:
                        os.kill(gc_pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_terminate_process_group_guarantees_sigkill_on_second_signal(self) -> None:
        class _StopRequested(BaseException):
            pass

        fake_proc = mock.MagicMock(spec=subprocess.Popen)
        fake_proc.pid = 424242
        fake_proc.returncode = None
        fake_proc.poll.return_value = None
        fake_proc.wait.return_value = -signal.SIGKILL

        signals_sent: list[tuple[int, int]] = []

        def fake_killpg(pgid: int, sig: int) -> None:
            signals_sent.append((pgid, sig))

        for interrupt_exc in (KeyboardInterrupt(), SystemExit(143), _StopRequested()):
            signals_sent.clear()
            with self.subTest(exc=type(interrupt_exc).__name__):
                with mock.patch.object(wd.os, "getpgid", return_value=424242), mock.patch.object(
                    wd.os, "killpg", side_effect=fake_killpg
                ):
                    with self.assertRaises(type(interrupt_exc)):
                        wd.terminate_process_group(
                            fake_proc,
                            grace_seconds=5.0,
                            monotonic_fn=lambda: 100.0,
                            sleep_fn=mock.Mock(side_effect=interrupt_exc),
                        )
                self.assertIn((424242, signal.SIGTERM), signals_sent)
                self.assertIn((424242, signal.SIGKILL), signals_sent)

    def test_terminate_process_group_preserves_first_signal_over_second_signal(self) -> None:
        fake_proc = mock.MagicMock(spec=subprocess.Popen)
        fake_proc.pid = 424242
        fake_proc.returncode = None
        fake_proc.poll.return_value = None
        fake_proc.wait.side_effect = [SystemExit(129), -signal.SIGKILL]

        signals_sent: list[tuple[int, int]] = []

        def fake_killpg(pgid: int, sig: int) -> None:
            signals_sent.append((pgid, sig))

        with mock.patch.object(wd.os, "getpgid", return_value=424242), mock.patch.object(
            wd.os, "killpg", side_effect=fake_killpg
        ):
            with self.assertRaises(SystemExit) as ctx:
                wd.terminate_process_group(
                    fake_proc,
                    grace_seconds=5.0,
                    monotonic_fn=lambda: 100.0,
                    sleep_fn=mock.Mock(side_effect=SystemExit(143)),
                )
        self.assertEqual(ctx.exception.code, 143)
        self.assertIn((424242, signal.SIGKILL), signals_sent)

        # Also verify run_single_attempt preserves first signal (SIGTERM=143)
        # when a second signal (SIGHUP=129) interrupts the grace wait in finally:.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", "import time; time.sleep(30)"],
                idle_seconds=10.0,
                kill_grace_seconds=5.0,
            )
            orig_terminate = wd.terminate_process_group

            def terminate_interrupted_by_sighup(
                proc: subprocess.Popen[bytes], **kwargs: object
            ) -> bool:
                return orig_terminate(
                    proc,
                    grace_seconds=5.0,
                    monotonic_fn=lambda: 100.0,
                    sleep_fn=mock.Mock(side_effect=SystemExit(129)),
                )

            with mock.patch.object(
                wd.selectors.DefaultSelector,
                "select",
                side_effect=SystemExit(143),
            ), mock.patch.object(
                wd,
                "terminate_process_group",
                side_effect=terminate_interrupted_by_sighup,
            ):
                with self.assertRaises(SystemExit) as ctx2:
                    wd.run_single_attempt(
                        cfg.cmd,
                        cfg,
                        stdout=io.BytesIO(),
                        stderr=io.BytesIO(),
                    )
            self.assertEqual(ctx2.exception.code, 143)

    def test_child_exited_no_reap_uses_waitid_wnowait_until_cleanup(self) -> None:
        fake_proc = mock.MagicMock(spec=subprocess.Popen)
        fake_proc.pid = 77777
        fake_proc.returncode = None
        fake_proc.poll.side_effect = AssertionError("poll must not be called when waitid is available")

        waitid_calls: list[tuple[int, int, int]] = []

        def fake_waitid(idtype: int, pid: int, options: int) -> object:
            waitid_calls.append((idtype, pid, options))
            return object()  # Non-None siginfo indicates child exited

        with mock.patch.object(wd.os, "waitid", side_effect=fake_waitid, create=True), \
            mock.patch.object(wd.os, "P_PID", 1, create=True), \
            mock.patch.object(wd.os, "WEXITED", 4, create=True), \
            mock.patch.object(wd.os, "WNOWAIT", 0x1000000, create=True), \
            mock.patch.object(wd.os, "WNOHANG", 1, create=True):
            exited = wd._child_exited_no_reap(fake_proc)

        self.assertTrue(exited)
        self.assertEqual(waitid_calls, [(1, 77777, 4 | 0x1000000 | 1)])
        self.assertIsNone(fake_proc.returncode)

        # End-to-end with run_single_attempt: proc remains unreaped (returncode is None)
        # upon entering terminate_process_group when waitid reports exit.
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", "print('done', flush=True)"],
                idle_seconds=5.0,
                kill_grace_seconds=0.5,
            )
            out_buf = io.BytesIO()
            seen_returncode_at_cleanup: list[int | None] = []
            orig_terminate = wd.terminate_process_group

            def spy_terminate(proc: subprocess.Popen[bytes], **kwargs: object) -> bool:
                seen_returncode_at_cleanup.append(proc.returncode)
                return orig_terminate(proc, **kwargs)  # type: ignore[arg-type]

            # Report exit via waitid only once the child has written 'done\n'
            # and had a brief moment to finish exit(0), keeping proc unreaped.
            def real_sim_waitid(idtype: int, pid: int, options: int) -> object | None:
                waitid_calls.append((idtype, pid, options))
                if b"done\n" in out_buf.getvalue():
                    time.sleep(0.05)
                    return object()
                return None

            waitid_calls.clear()
            with mock.patch.object(wd.os, "waitid", side_effect=real_sim_waitid, create=True), \
                mock.patch.object(wd.os, "P_PID", 1, create=True), \
                mock.patch.object(wd.os, "WEXITED", 4, create=True), \
                mock.patch.object(wd.os, "WNOWAIT", 0x1000000, create=True), \
                mock.patch.object(wd.os, "WNOHANG", 1, create=True), \
                mock.patch.object(wd, "terminate_process_group", side_effect=spy_terminate):
                res = wd.run_single_attempt(
                    cfg.cmd,
                    cfg,
                    stdout=out_buf,
                    stderr=io.BytesIO(),
                )
            self.assertEqual(seen_returncode_at_cleanup, [None])
            self.assertEqual(res.returncode, 0)

    def test_terminate_process_group_skips_getpgid_when_already_reaped(self) -> None:
        fake_proc = mock.MagicMock(spec=subprocess.Popen)
        fake_proc.pid = 515151
        fake_proc.returncode = 0
        fake_proc.poll.return_value = 0
        fake_proc.wait.return_value = 0

        with mock.patch.object(
            wd.os, "getpgid", side_effect=AssertionError("must not call getpgid after reap")
        ), mock.patch.object(wd.os, "killpg", side_effect=ProcessLookupError):
            killed = wd.terminate_process_group(fake_proc, grace_seconds=0.5)
        self.assertFalse(killed)

    def test_run_single_attempt_does_not_double_cleanup_on_interrupt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", "print('ok', flush=True)"],
                idle_seconds=5.0,
                kill_grace_seconds=0.5,
            )
            calls: list[int] = []
            orig_terminate = wd.terminate_process_group

            def interrupting_terminate(
                proc: subprocess.Popen[bytes], **kwargs: object
            ) -> bool:
                calls.append(proc.pid)
                orig_terminate(proc, **kwargs)  # type: ignore[arg-type]
                raise SystemExit(143)

            with mock.patch.object(wd, "terminate_process_group", side_effect=interrupting_terminate):
                with self.assertRaises(SystemExit) as ctx:
                    wd.run_single_attempt(
                        cfg.cmd,
                        cfg,
                        stdout=io.BytesIO(),
                        stderr=io.BytesIO(),
                    )
            self.assertEqual(ctx.exception.code, 143)
            self.assertEqual(len(calls), 1)

    def test_drain_pipes_runs_non_blocking_pass_even_when_preempted_past_deadline(self) -> None:
        r_fd, w_fd = os.pipe()
        os.write(w_fd, b"buffered-before-exit\n")
        os.close(w_fd)
        r_file = os.fdopen(r_fd, "rb", buffering=0)
        os.set_blocking(r_fd, False)
        sel = wd.selectors.DefaultSelector()
        target = io.BytesIO()
        tail = bytearray()
        try:
            sel.register(r_file, wd.selectors.EVENT_READ, (r_file, target))
            # Simulate OS preemption: first monotonic() sets deadline=100.2,
            # second call immediately returns 200.0 (past deadline).
            with mock.patch.object(wd.time, "monotonic", side_effect=[100.0, 200.0, 200.0]):
                wd._drain_pipes(sel, tail, 4096, max_duration=0.2)
            self.assertEqual(target.getvalue(), b"buffered-before-exit\n")
            self.assertEqual(bytes(tail), b"buffered-before-exit\n")
        finally:
            try:
                sel.close()
            finally:
                if not r_file.closed:
                    r_file.close()

    def test_snapshot_workdir_passes_no_optional_locks_to_all_git_commands(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            calls.append(list(cmd))
            if "--is-inside-work-tree" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "true\n", "")
            if "--show-toplevel" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "/tmp/repo\n", "")
            if "HEAD" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "deadbeef\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(wd.subprocess, "run", side_effect=fake_run):
            snap = wd.snapshot_workdir(Path("/tmp/repo"))
        self.assertTrue(snap.is_git)
        self.assertGreaterEqual(len(calls), 4)
        for cmd in calls:
            self.assertEqual(cmd[0], "git")
            self.assertIn("--no-optional-locks", cmd)
        status_cmds = [c for c in calls if "status" in c]
        self.assertEqual(len(status_cmds), 1)
        self.assertIn("-z", status_cmds[0])

    def test_snapshot_workdir_parses_porcelain_z_special_filenames_and_renames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            subprocess.run(
                ["git", "init", "-q"],
                cwd=repo,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            orig = repo / "orig file.txt"
            orig.write_text("v0\n", encoding="utf-8")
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

            snap_clean = wd.snapshot_workdir(repo)

            # Create an untracked file with spaces, double quotes, and non-ASCII UTF-8
            special = repo / 'café "draft".txt'
            special.write_text("hello\n", encoding="utf-8")
            snap_special = wd.snapshot_workdir(repo)
            self.assertNotEqual(snap_clean, snap_special)
            self.assertEqual(snap_special.file_count, 1)
            self.assertGreater(snap_special.total_size, 0)

            # Updating the special file changes snapshot size/mtime (proves unescaped path was stat'd!)
            special.write_text("hello world updated!\n", encoding="utf-8")
            snap_special_updated = wd.snapshot_workdir(repo)
            self.assertNotEqual(snap_special, snap_special_updated)
            self.assertGreater(snap_special_updated.total_size, snap_special.total_size)

            # Perform a git mv rename to a name with spaces and quotes
            renamed = repo / 'renamed "café".txt'
            subprocess.run(
                ["git", "mv", str(orig.name), str(renamed.name)],
                cwd=repo,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            snap_renamed = wd.snapshot_workdir(repo)
            self.assertNotEqual(snap_special_updated, snap_renamed)
            self.assertEqual(snap_renamed.file_count, 2)
            # Ensure old path was NOT parsed as a bogus separate entry
            self.assertEqual(len(snap_renamed.status_lines), 2)

            # Modifying the renamed target updates the snapshot
            renamed.write_text("v0\nmore content in renamed file\n", encoding="utf-8")
            snap_renamed_edited = wd.snapshot_workdir(repo)
            self.assertNotEqual(snap_renamed, snap_renamed_edited)
            self.assertGreater(snap_renamed_edited.total_size, snap_renamed.total_size)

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
                f"p = Path({str(pid_file)!r})\n"
                "tmp_p = p.with_suffix('.tmp')\n"
                "tmp_p.write_text(str(os.getpid()))\n"
                "os.replace(tmp_p, p)\n"
                "print('ready', flush=True)\n"
                "time.sleep(30)\n"
            )
            cfg = self._make_config(
                tmp,
                cmd=[sys.executable, "-c", child_script],
                idle_seconds=5.0,
                kill_grace_seconds=0.5,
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
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        assert proc.stdout is not None
        # Deterministically wait until child exits without calling proc.poll()/wait()
        proc.stdout.read()
        proc.stdout.close()
        with mock.patch.object(wd.os, "getpgid", side_effect=ProcessLookupError):
            killed = wd.terminate_process_group(proc, grace_seconds=0.5)
        self.assertFalse(killed)
        self.assertIsNotNone(proc.returncode)

    def test_signals_to_watchdog_terminate_child_and_grandchild_process_group(self) -> None:
        test_signals = [
            sig
            for name in ("SIGTERM", "SIGHUP", "SIGQUIT")
            if (sig := getattr(signal, name, None)) is not None
        ]
        for sig in test_signals:
            with self.subTest(sig=sig.name), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                child_pid_file = tmp / "child.pid"
                gc_pid_file = tmp / "grandchild.pid"
                gc_script = (
                    "import os, time\n"
                    "from pathlib import Path\n"
                    f"p = Path({str(gc_pid_file)!r})\n"
                    "tmp_p = p.with_suffix('.tmp')\n"
                    "tmp_p.write_text(str(os.getpid()))\n"
                    "os.replace(tmp_p, p)\n"
                    "time.sleep(30)\n"
                )
                child_script = (
                    "import os, subprocess, sys, time\n"
                    "from pathlib import Path\n"
                    f"cp = Path({str(child_pid_file)!r})\n"
                    "tmp_cp = cp.with_suffix('.tmp')\n"
                    "tmp_cp.write_text(str(os.getpid()))\n"
                    "os.replace(tmp_cp, cp)\n"
                    f"subprocess.Popen([sys.executable, '-c', {gc_script!r}], "
                    "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                    f"gp = Path({str(gc_pid_file)!r})\n"
                    "deadline = time.monotonic() + 10.0\n"
                    "while not gp.exists() and time.monotonic() < deadline:\n"
                    "    time.sleep(0.02)\n"
                    "print('tree_up', flush=True)\n"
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
                        "0.5",
                        "--",
                        sys.executable,
                        "-c",
                        child_script,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                child_pid: int | None = None
                gc_pid: int | None = None
                try:
                    assert watchdog_proc.stdout is not None
                    line = watchdog_proc.stdout.readline()
                    self.assertIn(b"tree_up", line)
                    child_pid = int(child_pid_file.read_text().strip())
                    gc_pid = int(gc_pid_file.read_text().strip())

                    watchdog_proc.send_signal(sig)
                    rc = watchdog_proc.wait(timeout=5.0)
                    self.assertEqual(rc, 128 + int(sig))

                    # Both child and grandchild must be dead after watchdog exits
                    with self.assertRaises(ProcessLookupError):
                        os.kill(child_pid, 0)
                    with self.assertRaises(ProcessLookupError):
                        os.kill(gc_pid, 0)
                finally:
                    if watchdog_proc.poll() is None:
                        watchdog_proc.kill()
                        watchdog_proc.wait(timeout=2.0)
                    for pid in (child_pid, gc_pid):
                        if pid is not None:
                            try:
                                os.kill(pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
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

    def test_tz_option_cli_json_validation_and_watchdog_usage(self) -> None:
        cfg_default = wd.resolve_config(["--", "echo", "hi"])
        self.assertIsNone(cfg_default.tz)

        cfg_cli = wd.resolve_config(["--tz", "America/Chicago", "--", "echo", "hi"])
        self.assertEqual(cfg_cli.tz, "America/Chicago")

        cfg_limit_alias = wd.resolve_config(["--limit-pattern", "CUSTOM_THROTTLE", "--", "echo", "hi"])
        self.assertEqual(cfg_limit_alias.limit_regexes, ["CUSTOM_THROTTLE"])

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cfg_path = tmp / "watchdog.json"
            cfg_path.write_text(json.dumps({"cmd": ["echo", "hi"], "tz": "America/New_York"}))
            cfg_json = wd.resolve_config(["--config", str(cfg_path)])
            self.assertEqual(cfg_json.tz, "America/New_York")

            cfg_override = wd.resolve_config(["--config", str(cfg_path), "--tz", "UTC"])
            self.assertEqual(cfg_override.tz, "UTC")

            # End-to-end: run_watchdog passes cfg.tz to reset parser
            fixed_now = datetime(2026, 7, 15, 18, 0, 0, tzinfo=timezone.utc)
            sleeps: list[float] = []
            cfg_run = wd.WatchdogConfig(
                cmd=[
                    sys.executable,
                    "-c",
                    "print(\"You've hit your limit. resets 3pm\"); raise SystemExit(1)",
                ],
                resume_cmd=[sys.executable, "-c", "print('ok')"],
                tz="America/Chicago",
                reset_safety_pad_seconds=5.0,
                workdir=tmp,
                log_file=tmp / ".agent-watchdog.log",
            )
            rc = wd.run_watchdog(
                cfg_run,
                sleep_fn=sleeps.append,
                clock_fn=lambda: fixed_now,
                stdout=io.BytesIO(),
                stderr=io.BytesIO(),
            )
            self.assertEqual(rc, 0)
            self.assertEqual(sleeps, [7205.0])

        # Invalid timezone (including directory names like "America") rejected cleanly
        for bad_tz in ("Not/A_Real_Zone", "America"):
            with self.subTest(bad_tz=bad_tz):
                with self.assertRaises(ValueError):
                    wd.resolve_config(["--tz", bad_tz, "--", "echo", "hi"])
                err = io.StringIO()
                with mock.patch.object(sys, "stderr", err):
                    rc = wd.main(["--tz", bad_tz, "--", "echo", "hi"])
                self.assertEqual(rc, 2)
                self.assertIn("timezone", err.getvalue().lower())

    def test_docs_and_cli_help_mention_stream_json_buffering_caveat(self) -> None:
        self.assertIsNotNone(wd.__doc__)
        assert wd.__doc__ is not None
        self.assertIn("--output-format stream-json --verbose", wd.__doc__)
        self.assertIn("--idle", wd.__doc__)

        help_text = wd.build_arg_parser().format_help()
        normalized_help = " ".join(help_text.split())
        self.assertIn("--output-format stream-json --verbose", normalized_help)
        self.assertIn("--idle", normalized_help)
        self.assertIn("before SIGKILL when cleaning up a child process group", normalized_help)
        self.assertNotIn("SIGKILL on hang", normalized_help)

    def test_main_restores_signal_handlers_on_exit(self) -> None:
        tracked = [
            sig
            for name in ("SIGTERM", "SIGHUP", "SIGQUIT")
            if (sig := getattr(signal, name, None)) is not None
        ]
        before = {sig: signal.getsignal(sig) for sig in tracked}
        with tempfile.TemporaryDirectory() as td:
            rc = wd.main(["--workdir", td, "--", sys.executable, "-c", "pass"])
        self.assertEqual(rc, 0)
        after = {sig: signal.getsignal(sig) for sig in tracked}
        self.assertEqual(before, after)

    def test_main_preserves_ignored_sighup_for_nohup(self) -> None:
        sighup = getattr(signal, "SIGHUP", None)
        if sighup is None:
            self.skipTest("SIGHUP not available on this platform")
        prev = signal.getsignal(sighup)
        observed_during_run: list[object] = []
        try:
            signal.signal(sighup, signal.SIG_IGN)
            with mock.patch.object(
                wd,
                "run_watchdog",
                side_effect=lambda _cfg: (observed_during_run.append(signal.getsignal(sighup)), 0)[1],
            ):
                rc = wd.main(["--", "echo", "hi"])
            self.assertEqual(rc, 0)
            self.assertEqual(observed_during_run, [signal.SIG_IGN])
            self.assertEqual(signal.getsignal(sighup), signal.SIG_IGN)
        finally:
            signal.signal(sighup, prev)


if __name__ == "__main__":
    unittest.main()
