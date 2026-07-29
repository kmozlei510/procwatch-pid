from __future__ import annotations

import os
import shlex
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence


@dataclass(frozen=True)
class PidObservation:
    path: str
    pid: int | None
    exists: bool
    alive: bool
    reason: str
    observed_at: float


@dataclass(frozen=True)
class RestartPolicy:
    command: tuple[str, ...]
    cooldown_seconds: float = 10.0
    max_restarts: int = 3


@dataclass
class WatchState:
    restarts: int = 0
    last_restart_at: float | None = None


@dataclass(frozen=True)
class RestartDecision:
    should_restart: bool
    reason: str


def parse_pid(text: str) -> int:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError('empty pid file')
    try:
        pid = int(cleaned)
    except ValueError as exc:
        raise ValueError(f'invalid pid: {cleaned}') from exc
    if pid <= 0:
        raise ValueError('pid must be positive')
    return pid


def process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_observation(path: str | Path, *, clock: Callable[[], float] = time.time, alive: Callable[[int], bool] = process_alive) -> PidObservation:
    target = Path(path)
    now = clock()
    if not target.exists():
        return PidObservation(str(target), None, False, False, 'missing pid file', now)
    try:
        pid = parse_pid(target.read_text(encoding='utf-8'))
    except OSError as exc:
        return PidObservation(str(target), None, True, False, f'unreadable pid file: {exc.__class__.__name__}', now)
    except ValueError as exc:
        return PidObservation(str(target), None, True, False, str(exc), now)
    if alive(pid):
        return PidObservation(str(target), pid, True, True, 'process running', now)
    return PidObservation(str(target), pid, True, False, 'process not found', now)


def restart_decision(observation: PidObservation, policy: RestartPolicy, state: WatchState, *, clock: Callable[[], float] = time.time) -> RestartDecision:
    if observation.alive:
        return RestartDecision(False, 'process running')
    if not policy.command:
        return RestartDecision(False, 'restart command not configured')
    if state.restarts >= policy.max_restarts:
        return RestartDecision(False, 'restart budget exhausted')
    now = clock()
    if state.last_restart_at is not None and now - state.last_restart_at < policy.cooldown_seconds:
        return RestartDecision(False, 'cooldown active')
    return RestartDecision(True, observation.reason)


def parse_command(parts: Sequence[str]) -> tuple[str, ...]:
    if len(parts) == 1:
        return tuple(shlex.split(parts[0]))
    return tuple(parts)


class Journal:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, observed_at REAL NOT NULL, pid INTEGER, action TEXT NOT NULL, detail TEXT NOT NULL)')
        self._conn.commit()

    def append(self, observation: PidObservation, action: str, detail: str) -> None:
        self._conn.execute('INSERT INTO events (observed_at, pid, action, detail) VALUES (?, ?, ?, ?)', (observation.observed_at, observation.pid, action, detail))
        self._conn.commit()

    def count(self) -> int:
        row = self._conn.execute('SELECT COUNT(*) FROM events').fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
