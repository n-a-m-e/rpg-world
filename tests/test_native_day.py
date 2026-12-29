import sqlite3
import unittest
from rpg_world.state import advance_native_day

class NativeDayTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('create table calendar(day integer)')
        self.c.execute('insert into calendar values(10)')
        self.c.commit()
        self.calls = []
        self.events = ['native event']

    def advance_connection(self, c, n):
        self.calls.append(n)
        c.execute('update calendar set day=day+?', (n,))
        return self.events

    def current_day(self, c):
        return c.execute('select day from calendar').fetchone()[0]

    def test_events_and_single_advance(self):
        self.assertIs(advance_native_day(self,self.c,11),self.events)
        self.assertEqual(self.calls,[1])
        self.assertEqual(self.current_day(self.c),11)

    def test_mismatch_and_caller_rollback(self):
        with self.assertRaises(AssertionError):
            with self.c:
                advance_native_day(self,self.c,12)
        self.assertEqual(self.current_day(self.c),10)

    def test_no_implicit_commit(self):
        advance_native_day(self,self.c,11)
        self.c.rollback()
        self.assertEqual(self.current_day(self.c),10)
