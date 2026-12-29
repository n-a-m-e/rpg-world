import json,sqlite3,unittest
from contextlib import closing
from migration.consolidated.cross_refresh import aeon_pending,aeon_rng_init,aeon_rng_probe
from rpg_world.state import sha

class Lifecycle(unittest.TestCase):
 def test_lifecycle(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('create table integration_clock(day,tick);insert into integration_clock values(2,10);create table actors(id,name);insert into actors values(142,"A");create table integration_checkpoint(payload);create table integration_receipts(event_key primary key,day,result);create table integration_projection_registry(key,sha256);')
   c.execute('insert into integration_checkpoint values(?)',(json.dumps({'current_projection':{'policy_evidence_gate':{'native_tally':'rejected','identity_verified':False,'claim':'x'}}}),));c.commit()
   snapshot={'missions':{'1':{'ends_tick':36000,'is_active':True}}}
   def assign(x):return x.get('snapshot',snapshot)
   with c: self.assertEqual(aeon_pending(c,assign),snapshot)
   with c: self.assertIsNone(aeon_pending(c,assign))
   def worker(x):
    s=json.loads(json.dumps(x['snapshot']));rng=x.get('rng',[1]);results=[]
    if x['tick']>=20 and s['missions']['1']['is_active']:
     s['missions']['1']['is_active']=False;results=['resolved'];rng=[2]
    return dict(snapshot=s,rng=rng,results=results)
   with c:aeon_rng_init(c,worker)
   before=list(c.iterdump());r=aeon_rng_probe(c,worker);self.assertTrue(r['actual_mission_active']);self.assertEqual(before,list(c.iterdump()))
   c.execute("update integration_aeon_rng set sha256='bad'")
   with self.assertRaises(AssertionError):aeon_rng_probe(c,worker)
