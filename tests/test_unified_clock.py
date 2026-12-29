import unittest, sqlite3, json, time
from pathlib import Path
from types import SimpleNamespace as N
from contextlib import closing
from migration.consolidated.cross_refresh import unified_clock
from rpg_world.state import sha

class UnifiedClockTest(unittest.TestCase):
 def test_clock_and_rollback(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('''create table calendar(day);insert into calendar values(3);create table integration_checkpoint(id,day,payload,memory,sha256);create table civilian_enterprises(id,cash);insert into civilian_enterprises values(1,20),(2,30);create table commercial_stock(enterprise_id,good_id,quantity);insert into commercial_stock values(1,2,4),(2,2,5);create table actors(id,current_location_id);insert into actors values(142,7),(645,8);''')
   blob=b'{"saved_at": 100}';payload={'trade_fixture':[1,2,0],'memory':{'645':{'seen_day':2}},'day':3}
   c.execute('insert into integration_checkpoint values(1,3,?,?,?)',(json.dumps(payload),blob,sha(blob)));c.commit()
   sim=N(current_day=lambda c:c.execute('select day from calendar').fetchone()[0],advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,)))
   def load(path,apply_decay):
    self.assertFalse(apply_decay);self.assertEqual(Path(path).read_bytes(),blob)
   def save(path,overwrite):
    self.assertTrue(overwrite);self.assertEqual(time.time_ns(),86500*10**9);Path(path).write_text(json.dumps({'saved_at':time.time()}))
   args=(sim,N(build_health_packet=lambda c,a:{'functional_capacity':90}),lambda:N(load=load,save=save))
   result=unified_clock(c,*args);self.assertEqual(result['projection']['day'],4);self.assertEqual(result['projection']['observation_day'],2);self.assertEqual(result['projection']['memory_time'],86500)
   day,b,h=c.execute('select day,memory,sha256 from integration_checkpoint').fetchone();self.assertEqual((day,h),(4,sha(b)));self.assertEqual(h,result['memory_hash'])
   c.rollback();self.assertEqual(sim.current_day(c),3);self.assertEqual(c.execute('select memory from integration_checkpoint').fetchone()[0],blob)
   c.execute("update integration_checkpoint set sha256='bad'")
   with self.assertRaises(AssertionError):unified_clock(c,*args)
   self.assertEqual(sim.current_day(c),3)
