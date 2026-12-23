"""Work-contract migration boundaries; native replay is recorded separately."""
import contextlib
import io
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rpg_world import economy
from rpg_world.information import SupplyScheduler
from rpg_world.state import connect, digest, dump, gameplay_digest


class WorkMigrationTest(unittest.TestCase):
    def test_gameplay_digest_normalizes_only_historical_audit_fields(self):
        # The first four native tables were normalized by the original work
        # revision; the story revision added the two interaction tables.
        audit_tables = ('enterprise_accounts', 'events', 'world_state',
                        'process_execution_log', 'interactions', 'interaction_actions')
        tables = (*audit_tables, 'other_gameplay')
        stamp = '2026-12-23 01:02:03'
        later = '2026-12-23 05:06:07'
        with sqlite3.connect(':memory:') as c:
            for table in tables:
                c.execute(f'create table {table}(tick integer,payload text,audit text)')
                c.execute(f'insert into {table} values(?,?,?)', (40, stamp, stamp))
            c.commit()
            original_raw = digest(c)
            original_gameplay = gameplay_digest(c)
            for table in tables:
                with self.subTest(table=table):
                    c.execute('begin immediate')
                    c.execute(f'update {table} set audit=?', (later,))
                    changed = digest(c)
                    self.assertNotEqual(changed, original_raw)
                    if table in audit_tables:
                        self.assertEqual(gameplay_digest(c), original_gameplay)
                    else:
                        self.assertNotEqual(gameplay_digest(c), original_gameplay)
                    self.assertEqual(digest(c), changed)
                    c.rollback()
                    # A time-looking gameplay payload, or a tick, must not
                    # be discarded even in an audit-normalized native table.
                    for column, value in (('payload', later), ('tick', 41)):
                        c.execute('begin immediate')
                        c.execute(f'update {table} set {column}=?', (value,))
                        self.assertNotEqual(gameplay_digest(c), original_gameplay)
                        c.rollback()
                    self.assertEqual(digest(c), original_raw)

    def test_raw_budget_preserves_initial_grain_and_counts_only_allocated_supply(self):
        # Exercise the real work invariant and regional budget SQL, not
        # unrelated native board/craft/calendar validation (covered by replay).
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(economy.SCHEMA + """
                create table civilian_enterprises(id integer,cash real);
                insert into civilian_enterprises values(1,8),(2,0);
                create table commercial_stock(enterprise_id integer,
                    good_id integer,quantity real);
                insert into commercial_stock values(1,12,8);
                insert into work_config values(1,'fixture',1,2,12,1,51,20);
            """)
            scheduler = SupplyScheduler.__new__(SupplyScheduler)
            scheduler.board = Mock(return_value=SimpleNamespace(
                contracts={}, live=lambda: []))
            scheduler.projection = Mock(return_value=(None, {}))
            scheduler.check_board = Mock()
            scheduler.sim = SimpleNamespace(current_day=lambda db: 2)
            with patch.object(economy.Scheduler, 'check'):
                self.assertEqual(scheduler.raw_budget(c), 8)
                before = digest(c)
                economy.WorkScheduler.check(scheduler, c)
                self.assertEqual(digest(c), before)
                for qty in (7, 9):
                    with self.subTest(raw=qty):
                        c.execute('update commercial_stock set quantity=?', (qty,))
                        before = digest(c)
                        with self.assertRaises(AssertionError):
                            economy.WorkScheduler.check(scheduler, c)
                        self.assertEqual(digest(c), before)
                c.executescript("""
                    create table supply_config(id integer);
                    create table supply_orders(quantity integer,status text);
                    insert into supply_orders values
                        (4,'allocated'),(4,'in_transit'),(4,'cancelled'),
                        (4,'lost'),(4,'quarantined');
                    update commercial_stock set quantity=12;
                """)
                before = digest(c)
                self.assertEqual(scheduler.raw_budget(c), 12)
                economy.WorkScheduler.check(scheduler, c)
                self.assertEqual(digest(c), before)
                for qty in (8, 16):
                    with self.subTest(regional_raw=qty):
                        c.execute('update commercial_stock set quantity=?', (qty,))
                        before = digest(c)
                        with self.assertRaises(AssertionError):
                            economy.WorkScheduler.check(scheduler, c)
                        self.assertEqual(digest(c), before)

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
