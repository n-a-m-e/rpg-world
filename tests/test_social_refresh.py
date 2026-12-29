import sqlite3,json,unittest
from contextlib import closing
from types import SimpleNamespace as N
from migration.consolidated.cross_refresh import social_refresh,recognize

class Recognizer:
 def __init__(self,world): self.people=world.town.residents
 def _excavate_rivalries(self):
  return [N(subjects=(a,b)) for a in self.people for b in self.people if a.dislikes(b)]

class SocialRefreshTests(unittest.TestCase):
 def test_projection_and_rollback(self):
  with closing(sqlite3.connect(':memory:')) as c:
   c.executescript('create table relationships(actor_a_id,actor_b_id,stance); insert into relationships values(1,2,-20),(2,1,-20),(140,645,30); create table actors(id,current_location_id); insert into actors values(1,9),(2,9); create table integration_clock(day,tick); insert into integration_clock values(313,10); create table integration_checkpoint(payload); insert into integration_checkpoint values(\'{}\'); create table integration_projection_registry(key,sha256);')
   ns={'StoryRecognizer':Recognizer}; self.assertEqual(recognize(c,ns),[(1,2)])
   result=social_refresh(c,ns); self.assertEqual(result['local_rivalries'],[(1,2)])
   self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['social_refresh_313']['day'],313)
   c.rollback(); self.assertEqual(c.execute('select payload from integration_checkpoint').fetchone()[0],'{}')
   c.execute('insert into relationships values(140,645,-30)'); c.execute('insert into actors values(140,9),(645,9)')
   with self.assertRaises(AssertionError): social_refresh(c,ns)
