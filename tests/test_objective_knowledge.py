import sqlite3,json,unittest
from migration.consolidated.objective_knowledge import derive_decision,derive_knowledge
from rpg_world.state import sha
class ObjectiveKnowledgeTests(unittest.TestCase):
    def test_decision(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_aevum(actor,day,tick,raw,h);create table integration_clock(day,tick);create table integration_map_objectives(actor,map_id,payload);create table actor_beliefs(actor_id,claim_id,stance);')
            c.execute('insert into integration_aevum values(1,2,96,?,?)',('{}',sha('{}')));c.execute('insert into integration_clock values(2,96)');c.execute('insert into integration_map_objectives values(1,?,?)',('map',json.dumps(dict(claim=3,status='pending'))));c.execute("insert into actor_beliefs values(1,3,'accepts')")
            score=lambda ch,w,a:{'score':int(a['name']=='map')}
            self.assertEqual(derive_decision(c,score)['selected'],'map');c.execute("update actor_beliefs set stance='rejects'");self.assertNotIn('map',derive_decision(c,score)['scores'])
    def test_knowledge(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_checkpoint(payload);create table integration_receipts(event_key,day,result);create table locations(id,notes);create table integration_rooms(site_id,room_id,geometry,layout_hash);create table integration_objects(site_id,object_id,room_id,kind,layout_hash);')
            c.execute('insert into integration_checkpoint values(?)',(json.dumps(dict(access_roundtrip=dict(actor=142,tick_before=1,tick_after=2,site=1,path=[[0,0]],return_path=[]))),));c.execute("insert into integration_receipts values('access-roundtrip:1',0,'exploration')");c.execute("insert into locations values(1,'layout')")
            for room,x in [('a',0),('b',2)]:
                c.execute('insert into integration_rooms values(1,?,?,?)',(room,json.dumps(dict(x=x,y=0,w=1,h=1)),sha('layout')));c.execute('insert into integration_objects values(1,?,?,?,?)',(room,room,'item',sha('layout')))
            rows,visited,total=derive_knowledge(c,lambda ids,room,locs,table:([i for i in ids if locs[i]==room],[]));self.assertEqual([r[1] for r in rows],['a']);self.assertEqual(total,2)
            c.execute("update integration_objects set layout_hash='bad'");self.assertRaises(AssertionError,derive_knowledge,c,lambda *a:None)
