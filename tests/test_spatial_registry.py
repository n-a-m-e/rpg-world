import json, sqlite3, unittest
from migration.consolidated.spatial_registry import rooms, objects, execute

class SpatialRegistryTests(unittest.TestCase):
    def test_rooms_objects(self):
        with sqlite3.connect(':memory:') as c:
            self.addCleanup(c.close)
            c.execute('create table locations(id integer primary key,parent_location_id integer,notes text)')
            l={'rooms':[dict(x=0,y=0,w=25,h=30,room_type='common_room',connected_to=[])], 'tiles':[[8]*25 for _ in range(30)]}
            c.execute('insert into locations values(134,5,?)',(json.dumps(l),)); c.commit()
            self.assertEqual(len(execute(c,'rooms',rooms)),1)
            self.assertEqual(len(execute(c,'objects',lambda c:objects(c,{8:'TABLE'}))),750)
            c.execute("update integration_rooms set layout_hash='bad'")
            with self.assertRaises(AssertionError): objects(c,{8:'TABLE'})
    def test_invalid_links(self):
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
        c.execute('create table locations(id,parent_location_id,notes)')
        c.execute('insert into locations values(134,5,?)',(json.dumps({'rooms':[{'connected_to':[1]}]}),))
        with self.assertRaises(AssertionError): rooms(c)
