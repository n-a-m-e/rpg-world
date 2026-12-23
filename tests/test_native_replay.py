"""Routine isolation tests for explicit native verification entrypoints."""
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import native_news, native_story, native_supply, native_work


class NativeReplayTest(unittest.TestCase):
    def assert_verifier_isolated(self, verifier, report=None, expected_message=None):
        # Test only wrapper isolation; the explicit native verifier exercises
        # the actual historical campaign, not this artificial fixture.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, db, result = (root / name for name in
                                ('parent.db', 'continuation.db', 'report.json'))
            for path, tick in ((base, 40), (db, 44)):
                with sqlite3.connect(path) as c:
                    c.execute('create table clock(tick integer)')
                    c.execute('insert into clock values(?)', (tick,))
            before = {p: p.read_bytes() for p in (base, db)}
            if report is None:
                report = {'tests': ['wrapper fixture only'], 'passed': 1}
            if expected_message is None:
                expected_message = 'ALL 1 CHECKS PASSED'

            def mutate_copies(args):
                for source, copy in ((base, args.base), (db, args.db)):
                    self.assertNotEqual(source, Path(copy))
                    with sqlite3.connect(copy) as c:
                        c.execute('update clock set tick=tick+1')
                return report

            with patch.object(verifier, 'run_checks',
                              side_effect=mutate_copies) as checks, \
                 contextlib.redirect_stdout(io.StringIO()) as stdout:
                verifier.main(['--sources', directory, '--base', str(base),
                                    '--db', str(db), '--results', str(result)])
            checks.assert_called_once()
            self.assertEqual(stdout.getvalue().strip(), expected_message)
            self.assertEqual(json.loads(result.read_text()), report)
            self.assertEqual(result.read_text(), json.dumps(report, indent=2,
                                                            sort_keys=verifier is not native_work))
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

            # An alias of either input must not be opened as the output report.
            hardlink = root / 'input-alias.db'
            hardlink.hardlink_to(base)
            for invalid in (base, db, hardlink):
                with self.subTest(invalid=invalid), \
                     patch.object(verifier, 'run_checks') as checks, \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        verifier.main(['--sources', directory, '--base', str(base),
                                            '--db', str(db), '--results', str(invalid)])
                    self.assertEqual(stopped.exception.code, 2)
                    checks.assert_not_called()
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

            for invalid in (base, root / 'missing.db'):
                with self.subTest(invalid=invalid), \
                     patch.object(verifier, 'run_checks') as checks, \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stopped:
                        verifier.main(['--sources', directory, '--base', str(base),
                                       '--db', str(invalid), '--results', str(result)])
                    self.assertEqual(stopped.exception.code, 2)
                    checks.assert_not_called()
            self.assertEqual(json.loads(result.read_text()), report)
            self.assertEqual({p: p.read_bytes() for p in (base, db)}, before)

    def test_native_supply_verifier_isolated(self):
        self.assert_verifier_isolated(native_supply)

    def test_native_story_verifier_isolated(self):
        self.assert_verifier_isolated(native_story)

    def test_native_news_verifier_isolated(self):
        self.assert_verifier_isolated(native_news)

    def test_native_work_verifier_isolated(self):
        # The historical work verifier uses a different report schema and
        # summary line, and does not include a separate "passed" field.
        self.assert_verifier_isolated(
            native_work,
            report={'parent_digest': 'parent', 'final_digest': 'example',
                    'tests': ['wrapper fixture only']},
            expected_message='PASS 1 checks; final example')
