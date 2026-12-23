"""Dependency-free scheduler boundary checks; actual engine replay is separate."""
import contextlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rpg_world import runtime
from rpg_world.information import pending_map_objectives
from rpg_world.state import connect, digest, dump


class SchedulerMigrationTest(unittest.TestCase):
    def test_duplicate_receipt_rejects_conflicting_request_without_mutation(self):
        scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.row_factory = sqlite3.Row
            c.executescript(runtime.SCHEMA)
            receipt = {'id': 'done', 'actor': 645, 'tick_before': 40, 'tick_after': 41}
            c.execute('insert into sched_actions values(?,?,?,?,?)',
                      ('done', 645, 40, dump({'dc': 12}), dump(receipt)))
            before = digest(c)
            self.assertEqual(scheduler.step(c, 'done'), receipt)
            self.assertEqual(scheduler.step(c, 'done', 645, 12), receipt)
            with self.assertRaisesRegex(ValueError, 'conflicting duplicate actor'):
                scheduler.step(c, 'done', 142)
            with self.assertRaisesRegex(ValueError, 'conflicting duplicate DC'):
                scheduler.step(c, 'done', 645, 13)
            self.assertEqual(digest(c), before)

    def test_pending_objectives_require_own_accepted_belief(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table explore_objectives(id text,actor integer,payload text,
                    claim integer,status text);
                create table actor_beliefs(actor_id integer,claim_id integer,stance text,
                    primary key(actor_id,claim_id));
                insert into explore_objectives values
                    ('verify:1',645,'{}',1,'pending'),
                    ('verify:2',645,'{}',2,'pending'),
                    ('verify:3',645,'{}',3,'pending'),
                    ('verify:4',645,'{}',4,'confirmed'),
                    ('verify:5',142,'{}',5,'pending'),
                    ('verify:6',645,'{}',6,'pending');
                insert into actor_beliefs values
                    (645,1,'accepts'),(645,2,'rejects'),(142,3,'accepts'),
                    (645,4,'accepts'),(142,5,'accepts'),(645,6,'accepts');
            """)
            before = digest(c)
            self.assertEqual(pending_map_objectives(c, 645), [
                ('verify:1', '{}', 1), ('verify:6', '{}', 6)])
            self.assertEqual(pending_map_objectives(c, 142), [('verify:5', '{}', 5)])
            self.assertEqual(digest(c), before)

    def test_fractional_roster_balances_are_rejected_not_rounded(self):
        scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table sched_accounts(actor integer,enterprise integer,food_good integer);
                create table civilian_enterprises(id integer,cash real,location_id integer);
                create table commercial_stock(enterprise_id integer,location_id integer,
                    good_id integer,quantity real);
                insert into sched_accounts values(645,106,2);
                insert into civilian_enterprises values(106,12,51);
                insert into commercial_stock values(106,51,2,3);
            """)
            self.assertEqual(scheduler.accounts(c), {
                645: {'enterprise': 106, 'good': 2, 'food': 3, 'cash': 12, 'location': 51}})
            for table, update, restore in (
                ('civilian_enterprises', 'cash=11.5', 'cash=12'),
                ('commercial_stock', 'quantity=2.5', 'quantity=3'),
            ):
                c.execute(f'update {table} set {update}')
                before = digest(c)
                with self.assertRaisesRegex(ValueError, 'Fractional accounting'):
                    scheduler.accounts(c)
                self.assertEqual(digest(c), before)
                c.execute(f'update {table} set {restore}')

    def test_scheduler_cli_refuses_later_layers_before_loading_engines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.db'
            prefix = ['--sources', directory, '--db', str(path)]
            for table, entrypoint in (
                ('work_config', 'rpg_world.economy'),
                ('story_config', 'rpg_world.story'),
                ('supply_config', 'rpg_world --layer supply'),
                ('news_config', 'rpg_world --layer news'),
            ):
                with sqlite3.connect(path) as c:
                    c.execute(f'create table {table}(id integer)')
                    before = digest(c)
                for command in (['run', '--prefix', 'probe'], ['step', 'probe'], ['verify']):
                    with self.subTest(table=table, command=command[0]), \
                         patch.object(runtime, 'Scheduler') as scheduler, \
                         contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            runtime.main(prefix + command)
                        self.assertEqual(stopped.exception.code, 2)
                        self.assertIn(entrypoint, err.getvalue())
                        scheduler.assert_not_called()
                        with connect(path) as c:
                            self.assertEqual(digest(c), before)

    def test_daily_probe_refuses_later_layer_on_disposable_copy(self):
        scheduler = Mock()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'parent.db'
            db = Path(directory) / 'probe.db'
            with sqlite3.connect(base) as c:
                c.executescript("""
                    create table sched_config(id integer);
                    create table news_config(id integer);
                """)
                before = digest(c)
            with self.assertRaisesRegex(ValueError, 'requires a scheduler-only checkpoint'):
                runtime.daily_meal_probe(scheduler, base, db, 645)
            self.assertEqual(scheduler.mock_calls, [])
            for path in (base, db):
                with connect(path) as c:
                    self.assertEqual(digest(c), before)
