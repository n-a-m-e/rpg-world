import sqlite3
import unittest
from types import SimpleNamespace
from migration.consolidated.witness_inference import revisit

class RevisitTest(unittest.TestCase):
    def test_visit_and_remote(self):
        for branch in ('visit','remote'):
            with self.subTest(branch=branch), sqlite3.connect(':memory:') as c:
                c.executescript('create table actors(id,current_location_id); insert into actors values(142,1),(645,2); create table locations(id,name); insert into locations values(1,"old"),(2,"new");')
                clock=[140]; events=[]
                def advance(c,n): clock[0]+=n
                def travel(c,kind,actor,target,metadata):
                    c.execute('update actors set current_location_id=? where id=?',(target,actor));return 'plan'
                def note(mem,key,name,location,*args): mem[key]=location;return 'observed'
                def stale(mem,subjects,actual): return mem['645']!=actual('645')
                sim=SimpleNamespace(current_day=lambda c:clock[0],advance_connection=advance,SimEvent=lambda *a,**kw:(a,kw),log_event=lambda c,e:events.append(e) or 1)
                result=revisit(c,1,branch,sim,SimpleNamespace(start_travel=travel),note,stale)
                self.assertEqual(result['end'],159)
                self.assertTrue(result['stale_before'])
                self.assertEqual(result['stale_after'],branch=='remote')
                self.assertEqual(result['memory']['645'],'2' if branch=='visit' else '1')
                self.assertEqual(events[0][1]['visibility'],'private')
