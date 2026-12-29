import sqlite3,json,unittest
from migration.consolidated.cross_refresh import clock_guard

class ClockGuardTest(unittest.TestCase):
 def test_guard(self):
  with sqlite3.connect(':memory:') as c:
   c.execute('create table integration_checkpoint(day,payload)')
   c.execute('create table integration_aevum(tick)')
   c.execute('insert into integration_checkpoint values(?,?)',(306,json.dumps({'current_projection':{'action_tick':306*48+2}})))
   c.execute('insert into integration_aevum values(?)',(306*48+2,));c.commit()
   result=clock_guard(c)
   self.assertEqual(set(result['rejected']),{'reverse','wrong_day','actor_clock_drift'})
   self.assertEqual(c.execute('select tick from integration_aevum').fetchone()[0],306*48+2)
   self.assertTrue(result['unchanged_after_rejections'])
