import sqlite3,json,hashlib,sys,ast,random,subprocess
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent;f=p/'world.db';src=r/'unified_explore/src/Adventure-main';sys.path.insert(0,str(src));import items
ns={'random':random,'items':items};tree=ast.parse((src/'entities.py').read_text())
for name in ['create_map','get_map_value']:
 node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name);exec(compile(ast.Module(body=[node],type_ignores=[]),'upstream','exec'),ns)
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()))
def derive(c,actor,skill=100):
 rows=c.execute('select distinct k.room_id,k.receipt,k.tick,k.layout_hash,r.geometry,r.site_id from integration_object_knowledge k join integration_rooms r on r.room_id=k.room_id where k.actor_id=? order by k.room_id',(actor,)).fetchall();out=[]
 for rid,receipt,tick,h,g,site in rows:
  assert sha(c.execute('select notes from locations where id=?',(site,)).fetchone()[0])==h
  g=json.loads(g);key=sha(f'{actor}:{rid}:{receipt}:{skill}')[:8];random.seed(int(key,16));obj=N(world_size=100,item_type_objs={'parchment':N(base_value=1),'ink':N(base_value=1)},economy=N(set_base_value=lambda *a:None));obj.get_map_value=lambda lvl:ns['get_map_value'](obj,lvl)
  with patch('uuid.uuid4',return_value=N(hex=key)):
   m=ns['create_map'](obj,N(name=rid,gx=g['x'],gy=g['y']),creator=actor,cartography_lvl=skill)
  payload=json.dumps(dict(id=m.id,room=rid,site=site,recorded=[m.gx,m.gy],skill=skill,value=m.value),sort_keys=True);out.append((m.id,actor,rid,receipt,tick,h,payload))
 return out
def apply(c):
 rows=derive(c,142);assert len(rows)==2;assert not derive(c,645);assert not derive(c,140)
 for row in rows:c.execute('insert or ignore into integration_interior_maps values(?,?,?,?,?,?,?)',row)
 assert c.execute('select * from integration_interior_maps order by room_id').fetchall()==rows
 return rows
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  before=digest(c);print('fresh restore',apply(c));assert digest(c)==before
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_object_knowledge/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_interior_maps(id text primary key,actor integer references actors(id),room_id text references integration_rooms(room_id),receipt text references integration_receipts(event_key),tick integer,layout_hash text,payload text)');c.commit();before=digest(c);c.execute('begin immediate');print('trial',apply(c));c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');print('commit',apply(c));c.commit();after=digest(c);apply(c);assert digest(c)==after;print('duplicate no-op');print('low skill control',derive(c,142,1));assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print('integrity passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
