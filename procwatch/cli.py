from __future__ import annotations

import argparse
import subprocess
import sys
import time
from typing import Callable

from .model import Journal, RestartPolicy, WatchState, parse_command, read_observation, restart_decision


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='procwatch', description='Observe a PID file and optionally restart a command when the process disappears.')
    parser.add_argument('pid_file', help='Path to the PID file to watch')
    parser.add_argument('--restart', nargs='+', metavar='CMD', help='Command to run when the process is absent')
    parser.add_argument('--interval', type=float, default=5.0, help='Seconds between observations')
    parser.add_argument('--cooldown', type=float, default=10.0, help='Minimum seconds between restarts')
    parser.add_argument('--max-restarts', type=int, default=3, help='Maximum restart attempts per invocation')
    parser.add_argument('--journal', default='procwatch.sqlite3', help='SQLite journal path')
    parser.add_argument('--once', action='store_true', help='Observe once and exit')
    parser.add_argument('--dry-run', action='store_true', help='Report restart decisions without executing')
    return parser


def _run_restart(command: tuple[str, ...], dry_run: bool) -> tuple[int, str]:
    if dry_run:
        return 0, 'dry-run'
    completed = subprocess.run(command, check=False)
    return completed.returncode, 'executed'


def watch(args: argparse.Namespace, *, sleep: Callable[[float], None] = time.sleep) -> int:
    policy = RestartPolicy(command=parse_command(args.restart or ()), cooldown_seconds=args.cooldown, max_restarts=args.max_restarts)
    state = WatchState()
    journal = Journal(args.journal)
    exit_code = 0
    try:
        while True:
            observation = read_observation(args.pid_file)
            decision = restart_decision(observation, policy, state)
            action = 'observed'
            detail = observation.reason
            if decision.should_restart:
                code, run_detail = _run_restart(policy.command, args.dry_run)
                state.restarts += 1
                state.last_restart_at = time.time()
                action = 'restart'
                detail = f'{run_detail} exit={code}'
                if code != 0:
                    exit_code = 4
            journal.append(observation, action, detail)
            pid_text = observation.pid if observation.pid is not None else '-'
            print(f'pid={pid_text} alive={str(observation.alive).lower()} action={action} detail={detail}')
            if args.once:
                break
            sleep(args.interval)
    finally:
        journal.close()
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error('--interval must be positive')
    if args.cooldown < 0:
        parser.error('--cooldown must be non-negative')
    if args.max_restarts < 0:
        parser.error('--max-restarts must be non-negative')
    return watch(args)


if __name__ == '__main__':
    sys.exit(main())
