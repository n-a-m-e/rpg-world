"""Dependency-free scheduler boundary checks; actual engine replay is separate."""
import contextlib
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rpg_world import runtime
from rpg_world.economy import WorkScheduler
from rpg_world.information import pending_map_objectives
from rpg_world.state import connect, digest, dump, val


class SchedulerMigrationTest(unittest.TestCase):
    def test_meal_market_filter_excludes_work_sites_and_escrow(self):
        # Real seller selection SQL; the planner is a double only for this
        # inventory boundary, not a substitute for native meal/craft replay.
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table actors(id integer,current_location_id integer);
                create table civilian_enterprises(id integer,cash real,
                    location_id integer,status text);
                create table commercial_stock(id integer,enterprise_id integer,
                    location_id integer,good_id integer,quantity real);
                create table work_sites(enterprise integer);
                create table work_config(escrow integer);
                create table explore_clock(tick integer);
                insert into explore_clock values(40);
                insert into actors values(645,51);
                insert into civilian_enterprises values
                    (1,0,51,'active'),(2,0,51,'active'),
                    (3,2,51,'active'),(106,4,51,'active');
                insert into commercial_stock values
                    (10,1,51,2,2),(20,2,51,2,2),(30,3,51,2,2);
                insert into work_sites values(1);
                insert into work_config values(2);
            """)
            c.executescript(runtime.SCHEMA)
            c.execute('insert into sched_accounts values(645,106,2)')
            accounts = {645: dict(enterprise=106,good=2,food=0,cash=4,location=51)}
            base = runtime.Scheduler.__new__(runtime.Scheduler)
            work = WorkScheduler.__new__(WorkScheduler)
            for scheduler in (base, work):
                scheduler.planning_person = Mock(return_value={
                    'condition': {}, 'preferences': {}, 'routine': {}})
                scheduler.View = Mock()
                scheduler.goal = Mock()
                scheduler.planner = Mock()
                scheduler.planner.choose.return_value = {
                    'selected': {'steps': [{'recipe': 'purchase'}, {'recipe': 'prepare'}]}}
            before = digest(c)
            self.assertEqual(base.meal_view(c,645,accounts)[0]['enterprise'],1)
            self.assertEqual(work.meal_view(c,645,accounts)[0]['enterprise'],3)
            self.assertEqual(digest(c),before)
            c.execute('delete from commercial_stock where enterprise_id=1')
            before = digest(c)
            self.assertEqual(base.meal_view(c,645,accounts)[0]['enterprise'],2)
            self.assertEqual(work.meal_view(c,645,accounts)[0]['enterprise'],3)
            self.assertEqual(digest(c),before)
            c.execute('delete from commercial_stock where enterprise_id=3')
            before = digest(c)
            self.assertIsNone(work.meal_view(c,645,accounts))
            self.assertEqual(digest(c),before)

    def test_specialist_dispatch_persists_receipt_and_replans_at_midnight(self):
        # Test scheduler routing, not the native specialist handlers.
        for selected, method, status in (
            ('work:start:C-0001', 'job_action', 'in_progress'),
            ('work:deliver:C-0001', 'job_action', 'completed'),
            ('social:invite:142', 'social_action', 'invited'),
            ('market:bid', 'market_bid', 'unfilled'),
            ('market:delivery', 'food_delivery', 'completed'),
            ('aid:collect', 'aid_action', 'completed'),
            ('news:exchange:142', 'news_action', 'invited'),
        ):
            with self.subTest(selected=selected), sqlite3.connect(':memory:') as c:
                c.row_factory = sqlite3.Row
                c.executescript(runtime.SCHEMA + """
                    create table explore_clock(tick integer);
                    insert into explore_clock values(40);
                    create table explore_minds(actor integer,payload text);
                    insert into explore_minds values(645,'{"needs":{}}');
                    insert into sched_roster values(142,40),(645,40);
                    insert into sched_config values(1,645,'fixture');
                """)
                scheduler = runtime.Scheduler.__new__(runtime.Scheduler)
                scheduler.sim = Mock()
                scheduler.sim.current_day.side_effect = lambda db: scheduler.clock(db)//48
                scheduler.decide = lambda db, actor: {'selected': selected}
                scheduler.check = Mock()
                def advance(db, n):
                    db.execute('update explore_clock set tick=tick+?', (n,))
                    db.execute('update sched_roster set observed_tick=observed_tick+?', (n,))
                scheduler.advance = advance

                def handle(db, action, actor, decision):
                    scheduler.advance(db, 1)
                    return {'status': status, 'duration': 1}
                handler = Mock(side_effect=handle)
                setattr(scheduler, method, handler)
                receipt = scheduler.step(c, 'specialist:0')
                self.assertEqual(receipt['outcome']['status'], status)
                self.assertEqual(receipt['tick_after'], 41)
                self.assertEqual(val(c, 'select next_actor from sched_config'), 142)
                handler.assert_called_once_with(c, 'specialist:0', 645, {'selected': selected, 'dc': 12})
                before = digest(c)
                self.assertEqual(scheduler.step(c, 'specialist:0'), receipt)
                self.assertEqual(digest(c), before)
                handler.assert_called_once()
                c.execute('update explore_clock set tick=47')
                c.execute('update sched_roster set observed_tick=47')
                next_receipt = scheduler.step(c, 'specialist:midnight', 645)
                self.assertEqual(next_receipt['outcome']['status'], 'replan_next_day')
                self.assertEqual(next_receipt['tick_after'], 48)
                handler.assert_called_once()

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
