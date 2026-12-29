import unittest, sqlite3, json
from contextlib import closing
from migration.consolidated.cross_refresh import aeon_sync
from rpg_world.state import sha

class AeonSyncTest(unittest.TestCase):
 def fixture(self,c):
  c.executescript('create table integration_clock(tick,day);insert into integration_clock values(10,2);create table integration_aeon(tick,snapshot,sha256);create table integration_aeon_rng(state,sha256);')
  b=json.dumps({'missions':{'1':{'is_active':True}}});v='[1,2]'
  c.execute('insert into integration_aeon values(?,?,?)',(9,b,sha(b)))
  c.execute('insert into integration_aeon_rng values(?,?)',(v,sha(v)));c.commit()
 def worker(self,x):
  self.assertEqual(x['tick'],10);return dict(x,results=[])
 def test_sync_and_guard(self):
  with closing(sqlite3.connect(':memory:')) as c:
   self.fixture(c);c.execute('begin immediate');r=aeon_sync(c,self.worker)
   self.assertTrue(r['mission_active']);self.assertEqual(r['day'],2)
   self.assertEqual(c.execute('select tick from integration_aeon').fetchone()[0],10)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('update integration_aeon set tick=11')
   c.rollback();self.assertEqual(c.execute('select tick from integration_aeon').fetchone()[0],9)
 def test_reject_corruption_and_mutation(self):
  with closing(sqlite3.connect(':memory:')) as c:
   self.fixture(c)
   for worker in (lambda x:dict(x,results=[1]),lambda x:dict(x,results=[],rng=[]),lambda x:dict(x,results=[],snapshot={} )):
    with self.assertRaises(AssertionError):aeon_sync(c,worker)
   c.execute("update integration_aeon_rng set sha256='bad'")
   with self.assertRaises(AssertionError):aeon_sync(c,self.worker)
   self.assertEqual(c.execute('select tick from integration_aeon').fetchone()[0],9)
