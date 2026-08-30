import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from procwatch.cli import build_parser, main


class ParserTests(unittest.TestCase):
    def test_defaults(self):
        args = build_parser().parse_args(['app.pid'])
        self.assertEqual(args.interval, 5.0)
        self.assertFalse(args.once)
        self.assertIsNone(args.restart)

    def test_restart_tokens(self):
        args = build_parser().parse_args(['app.pid', '--restart', 'run/app', 'serve'])
        self.assertEqual(args.restart, ['run/app', 'serve'])


class MainTests(unittest.TestCase):
    def test_once_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / 'app.pid'
            pid_file.write_text('not-a-pid', encoding='utf-8')
            journal = Path(tmp) / 'events.sqlite3'
            output = io.StringIO()
            with redirect_stdout(output):
                code = main([
                    str(pid_file),
                    '--restart',
                    'run/app',
                    '--once',
                    '--dry-run',
                    '--journal',
                    str(journal),
                ])
            self.assertEqual(code, 0)
            self.assertIn('action=restart', output.getvalue())
            self.assertTrue(journal.exists())

    def test_rejects_zero_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / 'app.pid'
            pid_file.write_text('1', encoding='utf-8')
            with self.assertRaises(SystemExit):
                main([str(pid_file), '--interval', '0'])
