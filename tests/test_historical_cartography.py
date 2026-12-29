import json, sqlite3, unittest, uuid, random
from types import SimpleNamespace as N
from migration.consolidated.cartography import derive_received, derive_interior, apply_received, sha, digest

class CartographyTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:'); self.addCleanup(self.c.close)
  state=random.getstate(); self.addCleanup(random.setstate,state)
  self.ns={'get_map_value':lambda obj,skill:skill,'create_map':lambda obj,room,creator,cartography_lvl:N(id=uuid.uuid4().hex,gx=room.gx,gy=room.gy,value=obj.get_map_value(cartography_lvl))}
 def test_received(self):
  c=self.c; c.executescript('create table integration_map_reports(id,recipient,payload);create table actor_beliefs(actor_id,claim_id,stance,confidence);create table integration_received_maps(id primary key,actor,report,payload);')
  c.execute('insert into integration_map_reports values(?,?,?)',('r',645,json.dumps(dict(claim=908,content='A reports room 1:2 at local coordinates [99, 98]')))); c.execute("insert into actor_beliefs values(645,908,'accepts',.7)"); c.commit()
  before=digest(c); rows=apply_received(c,self.ns); self.assertEqual(json.loads(rows[0][3])['recorded'],[99,98]); self.assertFalse(json.loads(rows[0][3])['direct_observation']); c.rollback(); self.assertEqual(digest(c),before)
  self.assertEqual(apply_received(c,self.ns),rows); after=digest(c); self.assertEqual(apply_received(c,self.ns),rows); self.assertEqual(digest(c),after)
  c.execute("update actor_beliefs set stance='rejects'"); self.assertEqual(derive_received(c,645,self.ns),[]); self.assertEqual(derive_received(c,140,self.ns),[])
 def test_interior(self):
  c=self.c; c.executescript('create table integration_object_knowledge(room_id,receipt,tick,layout_hash,actor_id);create table integration_rooms(room_id,geometry,site_id);create table locations(id,notes);')
  c.execute('insert into locations values(1,?)',('layout',)); c.execute('insert into integration_rooms values(?,?,1)',('1:2',json.dumps(dict(x=3,y=4)))); c.execute('insert into integration_object_knowledge values(?,?,?,?,142)',('1:2','receipt',7,sha('layout')))
  rows=derive_interior(c,142,self.ns); self.assertEqual(rows,derive_interior(c,142,self.ns)); self.assertEqual(json.loads(rows[0][-1])['recorded'],[3,4]); self.assertEqual(derive_interior(c,645,self.ns),[]); self.assertNotEqual(rows,derive_interior(c,142,self.ns,1)); c.execute("update locations set notes='changed'"); self.assertRaises(AssertionError,derive_interior,c,142,self.ns)
