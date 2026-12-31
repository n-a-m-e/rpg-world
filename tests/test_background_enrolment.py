"""Qualification of explicit background enrolment through the native roster."""
import sqlite3
import unittest
from unittest.mock import patch
from rpg_world.runtime import Scheduler


class BackgroundEnrolmentTests(unittest.TestCase):
    def test_order_deduplication_and_atomic_failure(self):
        scheduler=Scheduler.__new__(Scheduler)
        with sqlite3.connect(':memory:') as c:
            c.executescript("""
                create table sched_biology(id text);
                insert into sched_biology values('native/unknown');
                create table sched_roster(actor integer);
                create table resolved(actor integer);
            """)
            c.execute('begin')
            def resolve(db,partition,uid,*,reason):
                actor=partition*100+uid
                db.execute('insert into resolved values(?)',(actor,))
                return actor
            def refresh(db):
                db.execute('insert into sched_roster select actor from resolved')
            with patch('rpg_world.population.resolve_background',side_effect=resolve) as native, \
                    patch.object(scheduler,'refresh_roster',side_effect=refresh):
                self.assertEqual(scheduler.enrol_background_batch(c,[(2,1),(1,2),(2,1)]),
                    {(1,2):102,(2,1):201})
                self.assertEqual([call.args[1:] for call in native.call_args_list],[(1,2),(2,1)])
            with patch('rpg_world.population.resolve_background',side_effect=resolve), \
                    patch.object(scheduler,'refresh_roster'):
                with self.assertRaisesRegex(ValueError,'lacks autonomous'):
                    scheduler.enrol_background_batch(c,[(3,1)])
            self.assertEqual(c.execute('select actor from resolved order by actor').fetchall(),[(102,),(201,)])
            c.rollback()
