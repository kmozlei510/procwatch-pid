import tempfile
import unittest
from pathlib import Path

from procwatch.model import (
    Journal,
    PidObservation,
    RestartPolicy,
    WatchState,
    parse_command,
    parse_pid,
    read_observation,
    restart_decision,
)


class ParsePidTests(unittest.TestCase):
    def test_valid_pid(self):
        self.assertEqual(parse_pid(' 4242 '), 4242)

    def test_empty_pid(self):
        with self.assertRaises(ValueError):
            parse_pid('  ')

    def test_non_positive_pid(self):
        with self.assertRaises(ValueError):
            parse_pid('0')


class ObservationTests(unittest.TestCase):
    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            observation = read_observation(Path(tmp) / 'app.pid')
        self.assertFalse(observation.exists)
        self.assertFalse(observation.alive)
        self.assertEqual(observation.reason, 'missing pid file')

    def test_running_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'app.pid'
            path.write_text('101', encoding='utf-8')
            observation = read_observation(path, alive=lambda pid: pid == 101)
        self.assertTrue(observation.alive)
        self.assertEqual(observation.pid, 101)


class DecisionTests(unittest.TestCase):
    def test_restart_when_absent(self):
        observation = PidObservation('app.pid', 9, True, False, 'process not found', 10.0)
        policy = RestartPolicy(('run/app',), cooldown_seconds=5.0, max_restarts=1)
        decision = restart_decision(observation, policy, WatchState(), clock=lambda: 12.0)
        self.assertTrue(decision.should_restart)

    def test_cooldown_blocks_restart(self):
        observation = PidObservation('app.pid', 9, True, False, 'process not found', 10.0)
        policy = RestartPolicy(('run/app',), cooldown_seconds=30.0, max_restarts=3)
        state = WatchState(restarts=1, last_restart_at=20.0)
        decision = restart_decision(observation, policy, state, clock=lambda: 25.0)
        self.assertFalse(decision.should_restart)
        self.assertEqual(decision.reason, 'cooldown active')

    def test_budget_blocks_restart(self):
        observation = PidObservation('app.pid', 9, True, False, 'process not found', 10.0)
        policy = RestartPolicy(('run/app',), cooldown_seconds=0.0, max_restarts=1)
        state = WatchState(restarts=1, last_restart_at=20.0)
        decision = restart_decision(observation, policy, state, clock=lambda: 25.0)
        self.assertFalse(decision.should_restart)
        self.assertEqual(decision.reason, 'restart budget exhausted')

    def test_parse_command_splits_single_string(self):
        self.assertEqual(parse_command(['run/app --verbose']), ('run/app', '--verbose'))


class JournalTests(unittest.TestCase):
    def test_append_and_count(self):
        observation = PidObservation('app.pid', None, False, False, 'missing pid file', 1.0)
        with tempfile.TemporaryDirectory() as tmp:
            with Journal(Path(tmp) / 'events.sqlite3') as journal:
                journal.append(observation, 'observed', 'missing')
                self.assertEqual(journal.count(), 1)
