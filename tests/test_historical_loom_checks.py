import sqlite3
import unittest
from migration.consolidated.loom_checks import resolve, apply, verify
from rpg_world.state import digest

class LoomChecks(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:'); self.addCleanup(self.c.close)
        self.c.executescript('''create table integration_clock(day,tick); insert into integration_clock values(3,4);
        create table actors(id,current_location_id); insert into actors values(142,9);
        create table integration_loom_checks(key text primary key,payload text);
        create table integration_objective_decisions(tick,actor,payload); insert into integration_objective_decisions values(4,142,'{"selected":1}');
        create table integration_map_objectives(map_id,actor,payload); insert into integration_map_objectives values(1,142,'{"status":"pending","claim":2,"coordinates":[1,2]}');
        create table actor_beliefs(actor_id,claim_id,stance); insert into actor_beliefs values(142,2,'accepts');''')
    def run_check(self,c,*args):
        return resolve(c,*args,lambda s,a,ctx: {'roll':ctx[1], 'degree':'success'},lambda s,actor,seed:(actor,seed))
    def test_determinism(self):
        x=self.run_check(self.c,142,'a',3,12)
        self.assertEqual(x,self.run_check(self.c,142,'a',3,12)); self.assertEqual(x['request']['location'],9)
        with self.assertRaises(ValueError): self.run_check(self.c,999,'a',3,12)
    def test_rollback_and_duplicate(self):
        h=digest(self.c); x=apply(self.c,self.run_check); self.c.rollback(); self.assertEqual(h,digest(self.c))
        self.assertEqual(x,apply(self.c,self.run_check)); self.c.commit(); h=digest(self.c)
        self.assertEqual(x,apply(self.c,self.run_check)); self.assertEqual(h,digest(self.c))
        self.c.execute("update actor_beliefs set stance='rejects'")
        with self.assertRaises(AssertionError): apply(self.c,self.run_check)
    def test_service_verify(self):
        import json
        x=self.run_check(self.c,142,'a',3,12); self.c.execute('insert into integration_loom_checks values(?,?)',('a',json.dumps(x)))
        self.assertEqual([x],verify(self.c,self.run_check)); self.c.execute('update integration_clock set tick=5')
        with self.assertRaises(AssertionError): verify(self.c,self.run_check)
