import json, sqlite3, unittest
from contextlib import closing
from types import SimpleNamespace
from migration.consolidated.movement_profiles import explore
from rpg_world.state import sha, digest

class ExplorationTests(unittest.TestCase):
    def test_map_gate_and_rollback(self):
        for correct in (False, True):
            with self.subTest(correct=correct), closing(sqlite3.connect(':memory:')) as c:
                c.executescript('create table actors(id,current_location_id); insert into actors values(142,5); create table locations(id integer primary key,name,kind,parent_location_id,notes); create table integration_checkpoint(id,day,payload,memory,sha256); create table integration_receipts(event_key primary key,day,result);')
                c.execute('insert into integration_checkpoint values(1,2,?,?,?)',(json.dumps({'location':5}),b'm',sha(b'm'))); c.commit()
                before=digest(c); calls=[]
                sim=SimpleNamespace(current_day=lambda c:2,SimEvent=lambda *a,**k:(a,k),log_event=lambda c,e:7)
                def path(mask,start,end):
                    calls.append('path'); return [(19,20)]
                def evaluate(state,check,context):
                    calls.append('check'); self.assertEqual(state['worldSeed'],0); self.assertEqual(context,5); return {'degree':'success'}
                layout={'tiles':[[8]*30 for _ in range(30)],'rooms':[]}
                c.execute('begin immediate'); result,s,h=explore(c,layout,{'correct':correct},sim,path,evaluate,lambda s,a,k:k)
                self.assertEqual(calls,['path','check'] if correct else [])
                self.assertEqual(result['position'],[19,20] if correct else None)
                self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],1)
                self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]),s)
                c.rollback(); self.assertEqual(digest(c),before)
