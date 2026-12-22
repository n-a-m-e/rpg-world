import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from rpg_world.runtime import daily_meal_probe
from rpg_world.state import connect, digest, val


class ProbeScheduler:
    """A minimal SQLite scheduler double for orchestration tests, not engine qualification."""
    def __init__(self, fail_at=None):
        self.sim = self
        self.fail_at = fail_at

    def clock(self, c):
        return val(c, 'select tick from clock')

    def current_day(self, c):
        return self.clock(c) // 48

    def check(self, c):
        assert val(c, 'pragma integrity_check') == 'ok'

    def action_exists(self, c, action):
        return c.execute('select 1 from actions where id=?', (action,)).fetchone() is not None

    def advance(self, c, n, sleep_actor=None):
        assert c.in_transaction
        c.execute('update clock set tick=tick+?', (n,))
        c.execute('insert into advances values (?,?)', (n, sleep_actor))

    def decide(self, c, actor):
        allowed = self.fail_at != self.current_day(c)
        return {'selected': 'sleep', 'scores': {'sleep': 100, **({'meal': 10} if allowed else {})},
                'meal': {'steps': ['prepare']} if allowed else None}

    def step(self, c, action, actor):
        assert c.in_transaction
        d = self.decide(c, actor)
        c.execute('insert into actions values (?,?,?)', (action, actor, json.dumps(d)))
        self.advance(c, 1)
        return {'selected': d['selected'], 'outcome': {
            'status': 'completed', 'food_consumed': 1, 'coin_conserved': True}}


class SchedulerProbeTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name) / 'base.db'
        self.db = Path(directory.name) / 'probe.db'
        with sqlite3.connect(self.base) as c:
            c.executescript("""
                create table sched_config(id integer);
                create table sched_roster(actor integer);
                insert into sched_roster values(645);
                create table clock(tick integer);
                insert into clock values(26);
                create table advances(n integer, sleep_actor integer);
                create table actions(id text primary key, actor integer, decision text);
            """)
            self.before = digest(c)

    def test_five_cycles_use_only_copy_and_report_committed_clocks(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            daily_meal_probe(ProbeScheduler(), self.base, self.db, 645)
        checkpoints = [json.loads(line.removeprefix('CHECKPOINT ')) for line in output.getvalue().splitlines()]
        self.assertEqual(checkpoints, [
            {'cycle': day, 'day': day, 'tick': 26 + day * 49}
            for day in range(1, 6)
        ])
        with connect(self.db) as c:
            self.assertEqual([tuple(r) for r in c.execute('select n,sleep_actor from advances')],
                             [(32, None), (16, 645), (1, None)] * 5)
            receipts = c.execute('select id,actor,decision from actions order by id').fetchall()
            self.assertEqual(len(receipts), 5)
            for i, (action, actor, decision) in enumerate(receipts):
                self.assertEqual((action, actor), (f'daily-meal-probe:{i}', 645))
                self.assertEqual(json.loads(decision)['selected'], 'meal')
                self.assertEqual(json.loads(decision)['autonomous_selected'], 'sleep')
        with connect(self.base) as c:
            self.assertEqual(digest(c), self.before)
        with self.assertRaises(FileExistsError):
            daily_meal_probe(ProbeScheduler(), self.base, self.db, 645)

    def test_unavailable_meal_stops_without_fake_receipt_or_checkpoint(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(ValueError, 'No feasible meal'):
                daily_meal_probe(ProbeScheduler(fail_at=2), self.base, self.db, 645)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        with connect(self.db) as c:
            self.assertEqual(val(c, 'select count(*) from actions'), 1)
            self.assertEqual(val(c, 'select tick from clock'), 123)
        with connect(self.base) as c:
            self.assertEqual(digest(c), self.before)
