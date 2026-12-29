import unittest,sqlite3,json,time
from types import SimpleNamespace
from pathlib import Path
from migration.consolidated.outcome_learning import learn
from rpg_world.state import sha,digest
class Memory:
    def __init__(self): self.link=SimpleNamespace(predicted_value=.7,last_observed=0)
    def load(self,path,apply_decay): self.link.predicted_value=json.loads(Path(path).read_bytes())['value']
    def observe(self,**kw): return self.link
    def get_links_for_event(self,key): return [self.link]
    def save(self,path,overwrite): Path(path).write_text(json.dumps(dict(saved_at=time.time(),value=self.link.predicted_value)))
class TestLearning(unittest.TestCase):
    def test_profiles(self):
        for profile,key in [('exploration','access-roundtrip:47'),('purchase','scarcity-purchase:47')]:
            with self.subTest(profile=profile):
                c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
                c.executescript('create table integration_receipts(event_key,day,result);create table integration_checkpoint(payload);create table integration_actor_memory(actor_id primary key,memory,sha256);create table integration_learning(receipt primary key,actor,source_tick,expectation,memory_hash);create table civilian_enterprises(id,owner_actor_id);insert into civilian_enterprises values(113,1);')
                c.execute('insert into integration_receipts values(?,?,?)',(key,1,profile)); c.execute('insert into integration_checkpoint values(?)',(json.dumps(dict(access_roundtrip=dict(tick_before=47,tick_after=48,path=[1],return_path=[2],actor=1,site=3),scarcity_purchase=dict(tick=48))),))
                if profile=='purchase':
                    b=b'{"saved_at":100,"value":0.7}'; c.execute('insert into integration_actor_memory values(?,?,?)',(1,b,sha(b)))
                c.commit(); before=digest(c); val=SimpleNamespace(POSITIVE=1)
                self.assertTrue(learn(c,key,profile,Memory,val)); trial=digest(c); c.rollback(); self.assertEqual(digest(c),before)
                self.assertTrue(learn(c,key,profile,Memory,val)); self.assertEqual(digest(c),trial); self.assertFalse(learn(c,key,profile,Memory,val))
                with self.assertRaises(ValueError): learn(c,'missing',profile,Memory,val)
                self.assertEqual(digest(c),trial)
