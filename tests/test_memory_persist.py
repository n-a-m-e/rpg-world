import sqlite3
import unittest
from rpg_world.characters import persist_memory
from rpg_world.state import sha

class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.executescript('create table explore_memory(actor integer primary key,memory blob,sha256 text); create table integration_actor_memory(actor_id integer primary key,memory blob,sha256 text);')
    def test_runtime_upsert_and_rollback(self):
        c=self.c
        self.assertEqual(persist_memory(c,1,b'a'),sha(b'a'))
        persist_memory(c,2,b'b'); c.commit()
        persist_memory(c,1,b'c')
        self.assertEqual(c.execute('select memory from explore_memory order by actor').fetchall(),[(b'c',),(b'b',)])
        c.rollback()
        self.assertEqual(c.execute('select memory from explore_memory where actor=1').fetchone(),(b'a',))
    def test_historical_modes(self):
        c=self.c
        persist_memory(c,1,b'a',historical=True,mode='insert')
        with self.assertRaises(sqlite3.IntegrityError):
            persist_memory(c,1,b'b',historical=True,mode='insert')
        persist_memory(c,1,b'b',historical=True,mode='replace')
        persist_memory(c,1,b'c',historical=True,mode='update')
        persist_memory(c,2,b'd',historical=True,mode='update')
        self.assertEqual(c.execute('select * from integration_actor_memory').fetchall(),[(1,b'c',sha(b'c'))])
    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            persist_memory(self.c,1,b'a',mode='replace')
