import json, sqlite3, unittest
from migration.consolidated.spatial_registry import access, execute, rooms

class AccessProjectionTests(unittest.TestCase):
    def test_policy_and_rollback(self):
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
        c.executescript('create table locations(id integer primary key,parent_location_id integer,notes text); create table actors(id integer primary key,current_location_id integer); insert into actors values(142,5),(645,5); create table integration_clock(tick integer); insert into integration_clock values(29);')
        l=dict(width=30,height=30,tiles=[[8]*30 for _ in range(30)],rooms=[dict(x=24,y=20,w=1,h=1,connected_to=[],room_type='kitchen')])
        c.execute('insert into locations values(134,5,?)',(json.dumps(l),)); c.commit()
        execute(c,'rooms',rooms)
        def worker(p):
            self.assertEqual(p['hour'],14)
            return [dict(actor=a,room=0,permitted=a==p['prop']['owner_eid']) for a in p['actors']]
        project=lambda c:access(c,lambda mask,start,end:[end],worker)
        v=execute(c,'access',project)
        self.assertEqual(v['paths']['142']['kitchen'],[])
        self.assertEqual(v['paths']['645']['common'],[[19,20]])
        self.assertEqual(project(c),v)
        c.execute("update integration_rooms set layout_hash='bad'")
        with self.assertRaises(AssertionError): project(c)
