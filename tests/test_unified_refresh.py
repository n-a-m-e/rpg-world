import unittest, sqlite3, json
from types import SimpleNamespace as N
from contextlib import closing
from pathlib import Path
from migration.consolidated.cross_refresh import unified_refresh
from rpg_world.state import sha

class UnifiedRefreshTest(unittest.TestCase):
 def test_projection_and_corruption(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('''create table integration_checkpoint(id,day,payload,memory,sha256);create table integration_actor_memory(actor_id,memory,sha256);create table civilian_enterprises(id,cash);insert into civilian_enterprises values(1,20),(2,30);create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(1,2,4),(2,2,5);create table actors(id,current_location_id);insert into actors values(142,7),(645,7);''')
   blob=b'{}'; payload={'trade_fixture':[1,2,0],'memory':{'645':{'seen_day':2}}}
   c.execute('insert into integration_checkpoint values(1,3,?,?,?)',(json.dumps(payload),blob,sha(blob)))
   c.execute('insert into integration_actor_memory values(645,?,?)',(blob,sha(blob)))
   loaded=[]
   def load(path,apply_decay):
    self.assertFalse(apply_decay);loaded.append(Path(path).read_bytes())
   args=(N(current_day=lambda c:3),N(build_health_packet=lambda c,a:{'functional_capacity':90}),lambda:N(load=load),lambda:N(choose=lambda v:{'selected':{'steps':['buy']}}),lambda *a:a,lambda a:{'condition':{},'preferences':{},'competencies':{'recipes':[]},'routine':{}},lambda *a:a)
   a=unified_refresh(c,*args);b=unified_refresh(c,*args)
   self.assertEqual(a,b);self.assertEqual(a['balances'],[20,30,4,5]);self.assertEqual(a['restored_actors'],[142,645]);self.assertEqual(a['knowledge_seen_day'],2);self.assertEqual(loaded,[blob]*4)
   raw=c.execute('select payload from integration_checkpoint').fetchone()[0];self.assertEqual(json.loads(raw)['current_projection'],a)
   c.execute("update integration_actor_memory set sha256='bad'")
   with self.assertRaises(AssertionError):unified_refresh(c,*args)
   self.assertEqual(c.execute('select payload from integration_checkpoint').fetchone()[0],raw)
