"""Work-contract migration boundaries; native replay is recorded separately."""
import contextlib
import io
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rpg_world import economy
from rpg_world.state import connect, digest, dump


class WorkMigrationTest(unittest.TestCase):
    def test_work_cash_transfer_preserves_native_balance_and_metadata(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table civilian_enterprises(id integer primary key,
                    cash real, updated_day integer);
                insert into civilian_enterprises values(1,8.5,2),(2,0,2);
                create table commercial_cash_transfers(day integer,
                    from_enterprise_id integer,to_enterprise_id integer,
                    amount real,transfer_kind text,metadata_json text);
            """)
            c.commit()
            before = digest(c)
            for amount in (0, -1, 9):
                with self.subTest(amount=amount), self.assertRaises(AssertionError):
                    economy.transfer_cash(c, 3, 1, 2, amount, 'escrow_funded',
                                          {'questless_contract': 'C-0001'})
                self.assertEqual(digest(c), before)
            c.execute('begin immediate')
            economy.transfer_cash(c, 3, 1, 2, 4, 'escrow_funded',
                                  {'questless_contract': 'C-0001'})
            self.assertEqual(c.execute(
                'select id,cash,updated_day from civilian_enterprises order by id'
            ).fetchall(), [(1, 4.5, 2), (2, 4.0, 2)])
            self.assertEqual(c.execute(
                'select * from commercial_cash_transfers'
            ).fetchone(), (3, 1, 2, 4.0, 'escrow_funded',
                           dump({'questless_contract': 'C-0001'})))
            c.rollback()
            self.assertEqual(digest(c), before)

    def test_work_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            prefix = ['--sources', directory, '--db', str(path)]
            with sqlite3.connect(path) as c:
                c.execute('create table work_config(id integer)')
            for table, entrypoint in (
                ('story_config', 'python -m rpg_world.story'),
                ('supply_config', 'python -m rpg_world --layer supply'),
                ('news_config', 'python -m rpg_world --layer news'),
            ):
                with sqlite3.connect(path) as c:
                    c.execute(f'create table {table}(id integer)')
                    before = digest(c)
                for command in (['run', '--prefix', 'probe'],
                                ['step', 'probe'], ['verify']):
                    with self.subTest(table=table, command=command[0]), \
                         patch.object(economy, 'WorkScheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            economy.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(entrypoint, err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)
                # Test the published module command with no upstream engines.
                result = subprocess.run(
                    [sys.executable, '-S', '-m', 'rpg_world.economy',
                     *prefix, 'step', 'probe'], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(entrypoint, result.stderr)
                with connect(path) as c:
                    self.assertEqual(digest(c), before)
