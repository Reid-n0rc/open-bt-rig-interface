<!--
SPDX-FileCopyrightText: 2026 Reid Crowe, N0RC
SPDX-License-Identifier: CC-BY-4.0
-->

# tools/dev

Optional, agent-neutral local development watchdog (#92, #177), Python 3 standard library only. **Never used by CI/CD** — CI runs plain GitHub Actions with no AI-agent or external service dependency.

`agent_watchdog.py` supervises any long-running local CLI agent or automation command, restarting stalled or crashed runs and pausing through usage/rate-limit windows with a structured UTC restart log.

## `claude -p` streaming and idle-window caveat

> [!IMPORTANT]
> In plain-text output mode, `claude -p` buffers `stdout` until the entire run finishes. If Claude spends longer than `--idle` (default `15` minutes) thinking, reading files, or running read-only tools without writing to the working tree, the watchdog sees neither output nor file changes and treats the run as hung.

To prevent false hang kills when wrapping `claude -p`, do one of the following:

1. **Stream incremental progress (recommended):** pass `--output-format stream-json --verbose` to both the initial command and `--resume-cmd`:

   ```sh
   python3 tools/dev/agent_watchdog.py \
     --resume-cmd 'claude -p "Continue from the current branch." --continue --output-format stream-json --verbose' \
     -- claude -p "<task>" --output-format stream-json --verbose
   ```

2. **Raise `--idle` for plain-text runs:** if you prefer plain-text output, set `--idle` above the longest expected quiet phase (for example, `--idle 45`).

## Key behavior and safety guarantees

- **Signal handling and process-group cleanup:** Handles `SIGINT`, `SIGTERM`, `SIGHUP`, and `SIGQUIT` cleanly and launches each attempt in its own session. On timeout, signal, or attempt exit, the watchdog kills the entire child process group (`SIGTERM`, then a guaranteed `SIGKILL` after `--kill-grace-seconds`, even if a second signal arrives during cleanup or the group leader has already exited) so closed terminals, SSH drops, and exited leaders never leave orphaned grandchildren.
- **Lock-free working-tree polling:** Tracks progress via `git --no-optional-locks status --porcelain=v1 -z` (alongside `HEAD` and changed-file mtimes/sizes, falling back to a bounded directory scan outside Git). Using `--no-optional-locks` avoids contending on `.git/index.lock` with agent commits, and `-z` handles spaces, quotes, and UTF-8 paths without C-quoting issues.
- **Scoped usage-limit detection and timezone-aware resets:** Scans only the trailing output window with specific usage-limit patterns, preventing normal crashes, diffs, or test output that merely mention `"rate limit"` from triggering multi-hour backoff. When a limit matches, the watchdog parses explicit reset timestamps (pipe-delimited Unix epoch, ISO-8601, relative duration, or wall-clock time like `"resets 3pm"`) or falls back to capped exponential backoff (`1 h` → `5 h`). Timezone-less wall-clock reset times default to the host's local timezone and can be overridden with `--tz`.
- **POSIX exit codes:** Maps signal-terminated child exit codes (`-signum`) to POSIX `128 + signal` (for example, `143` for `SIGTERM` and `137` for `SIGKILL`).
- **Structured restart log:** Appends UTC entries (`event`, `reason`, `attempt`, `detail`, and optional `sleep_seconds`/`exit_code`) to `.agent-watchdog.log` (gitignored, relative to `--workdir`, and excluded from working-tree progress polling).

## CLI options and JSON `--config`

Pass the command via `--cmd` or as positional arguments after `--`. Any option can also be stored in a JSON file passed to `--config`; CLI flags override config values. Unknown keys in `--config` are rejected.

| CLI flag | JSON `--config` key | Default | Description |
|---|---|---|---|
| `--config <path>` | — | — | Optional JSON config file (may include `$schema`). |
| `--cmd <str>` / `-- <args...>` | `cmd` | *(required)* | Initial command (string or string list in JSON). |
| `--resume-cmd <str>` | `resume_cmd` | Initial `cmd` | Command used on hang, crash, or usage-limit restart. |
| `--limit-regex <regex>` / `--limit-pattern <regex>` | `limit_regexes` | Built-in list | Repeatable regex (list in JSON) overriding default usage-limit patterns. |
| `--idle <min>` | `idle` / `idle_minutes` | `15` | Idle timeout in minutes before declaring a hang. |
| `--idle-seconds <sec>` | `idle_seconds` | — | Idle timeout in seconds (overrides `--idle`; useful for testing). |
| `--max-restarts <n>` | `max_restarts` | `3` | Maximum crash/hang restarts before aborting. |
| `--max-limit-retries <n>` | `max_limit_retries` | `10` | Maximum usage-limit sleep+resume cycles before aborting. |
| `--backoff-initial-seconds <sec>` | `backoff_initial_seconds` | `3600` | Initial backoff when no reset timestamp can be parsed. |
| `--backoff-max-seconds <sec>` | `backoff_max_seconds` | `18000` | Cap on exponential usage-limit backoff. |
| `--reset-safety-pad-seconds <sec>` | `reset_safety_pad_seconds` | `5` | Extra padding added after a parsed reset timestamp. |
| `--kill-grace-seconds <sec>` | `kill_grace_seconds` | `10` | Grace period after `SIGTERM` before `SIGKILL` when cleaning up a child process group. |
| `--poll-interval-seconds <sec>` | `poll_interval_seconds` | `1` | Working-tree snapshot poll interval. |
| `--tz <zone>` | `tz` | Local timezone | Timezone for timezone-less reset timestamps (IANA timezone name, e.g. `America/Chicago` or `UTC`). |
| `--workdir <path>` | `workdir` | `.` | Working directory to run the command in and monitor. |
| `--log-file <path>` | `log_file` | `.agent-watchdog.log` | Restart log path (relative paths resolve under `--workdir`). |
| *(config only)* | `tail_bytes` | `65536` | Bounded output tail buffer size in bytes. |

Idle timeout precedence: CLI `--idle-seconds` > CLI `--idle` > config `idle_seconds` > config `idle_minutes` > config `idle` > default (`15` min).

Example JSON config:

```json
{
  "cmd": ["claude", "-p", "<task>", "--output-format", "stream-json", "--verbose"],
  "resume_cmd": ["claude", "-p", "Continue from the current branch.", "--continue", "--output-format", "stream-json", "--verbose"],
  "idle": 15,
  "max_restarts": 3,
  "tz": "America/Chicago",
  "workdir": ".",
  "log_file": ".agent-watchdog.log"
}
```

Run with:

```sh
python3 tools/dev/agent_watchdog.py --config watchdog.json
```

## Running unit tests locally

Run the unit test suite from the repository root:

```sh
python3 -m unittest discover -v -s tools/dev -p 'test_*.py'
```

CI runs these tests in `.github/workflows/checks.yml` with plain Python and no AI tools or network calls.
