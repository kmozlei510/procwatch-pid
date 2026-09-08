# procwatch-pid

`procwatch` observes a PID file and can restart a command when the recorded process is absent. It is intended for small supervised services where a full supervisor is unnecessary. The implementation uses only the Python standard library and records observations in a local SQLite journal.

## Quick start

Run one observation against a PID file:

    python -m procwatch.cli run/app.pid --once

Restart `run/app` when the PID is stale:

    python -m procwatch.cli run/app.pid --restart run/app --interval 5 --cooldown 15

## Command reference

| Flag or argument | Default | Meaning |
| --- | --- | --- |
| `pid_file` | required | Path to the file containing the supervised PID. |
| `--restart CMD...` | unset | Command tokens executed after a stale or missing PID observation. |
| `--interval SECONDS` | `5.0` | Delay between observations in continuous mode. |
| `--cooldown SECONDS` | `10.0` | Minimum delay between restart attempts. |
| `--max-restarts N` | `3` | Restart budget for one invocation. |
| `--journal PATH` | `procwatch.sqlite3` | SQLite database for observation and restart events. |
| `--once` | off | Perform one observation and exit. |
| `--dry-run` | off | Report a restart decision without executing the command. |

Exit status is `0` for a completed observation or successful restart, `2` for invalid arguments, and `4` when a restart command returns a non-zero status.

## Observed output

A dry run against an invalid PID file:

    $ printf 'not-a-pid' > run/app.pid
    $ python -m procwatch.cli run/app.pid --restart run/app --once --dry-run
    pid=- alive=false action=restart detail=dry-run exit=0

Each line is also appended to the SQLite journal. The `events` table stores `observed_at`, `pid`, `action`, and `detail`.

## Design notes

`read_observation` separates file parsing from process checks so tests can inject a clock or liveness predicate. `restart_decision` applies the restart budget and cooldown before `cli.watch` executes a command. The journal is append-only and uses a single connection per invocation.

## Tests

    python -m unittest discover -s tests -v

## Limitations

The watcher does not daemonize itself, so use a service manager or terminal multiplexer for long-running supervision. It treats permission errors as evidence that a process exists. The journal is local and intentionally minimal.

Distributed under the MIT license; see `LICENSE`.
