import json
import sqlite3
import unittest
from migration.consolidated.site_transition import apply, layout_mask
from rpg_world.state import sha, digest

class SiteTransition(unittest.TestCase):
    def test_round_trip_and_rollback(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_checkpoint(day,payload); create table actors(id,current_location_id); create table locations(id,notes,name); create table integration_position(actor_id,site_id,x,y,day); create table integration_receipts(event_key primary key,day,result); insert into actors values(142,5),(645,5);')
            raw=json.dumps(dict(tiles=[[8]*30 for _ in range(30)],rooms=[]))
            c.execute('insert into locations values(134,?,"site"),(5,null,"parent")',(raw,))
            s=dict(exploration=dict(actor=142,site=134,parent=5,layout_hash=sha(raw)),current_projection=dict(actors={},investigation={}))
            c.execute('insert into integration_checkpoint values(1,?)',(json.dumps(s),)); c.commit()
            def move(c,kind,a,loc): c.execute('update actors set current_location_id=? where id=?',(loc,a))
            def astar(mask,start,end): return [(19,y) for y in range(start[1]+(1 if end[1]>start[1] else -1),end[1]+(1 if end[1]>start[1] else -1),1 if end[1]>start[1] else -1)]
            def crash(code): raise RuntimeError(code)
            before=digest(c)
            with self.assertRaises(RuntimeError), c: apply(c,'entry',lambda c:1,move,astar,crash=crash)
            self.assertEqual(digest(c),before)
            with c: apply(c,'entry',lambda c:1,move,astar)
            after=digest(c)
            with c: apply(c,'entry',lambda c:1,move,astar)
            self.assertEqual(digest(c),after)
            notes=[]
            with c: apply(c,'rejoin',lambda c:1,move,astar,lambda *args:notes.append(args))
            self.assertEqual(c.execute('select current_location_id from actors where id=142').fetchone(),(5,))
            self.assertIsNone(c.execute('select * from integration_position').fetchone())
            self.assertEqual(len(notes),1)
    def test_mask(self):
        raw=json.dumps(dict(tiles=[[8,8],[8,8]],rooms=[dict(room_type='private',x=1,y=0,w=1,h=1)]))
        self.assertEqual(layout_mask(raw,sha(raw)).tolist(),[[1,1],[0,1]])
        with self.assertRaises(AssertionError): layout_mask(raw,'bad')
