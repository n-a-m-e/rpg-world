import ast,zipfile,sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
with zipfile.ZipFile(r/'autonomous_world-main.zip') as z:
 source=z.read('autonomous_world-main/game/settings.py').decode()
 names={'TABLE','BED','CHEST','FIREPLACE','THRONE','BOOKSHELF','BARREL','ANVIL','FORGE_FIRE','FOUNTAIN','PILLAR','ALTAR'}
 codes={n.value.value:n.targets[0].id for n in ast.parse(source).body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names and isinstance(n.value,ast.Constant)}
def project(c):
 raw=c.execute('select notes from locations where id=134').fetchone()[0];l=json.loads(raw);h=sha(raw);rooms=c.execute('select room_id,layout_hash,geometry from integration_rooms where site_id=134').fetchall();assert all(a[1]==h for a in rooms);out=[]
 for y,row in enumerate(l['tiles']):
  for x,t in enumerate(row):
   if t not in codes:continue
   ids=[i for i,_,g in rooms if (a:=json.loads(g))['x']<=x<a['x']+a['w'] and a['y']<=y<a['y']+a['h']];assert len(ids)==1,(x,y,ids)
   out.append((f'134:0:{x}:{y}',134,ids[0],x,y,codes[t],h))
 return sorted(out)
def verify(c):
 assert project(c)==c.execute('select * from integration_objects order by object_id').fetchall();assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:verify(c);print('fresh process object reconciliation passed')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_explore_learning/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_objects(object_id text primary key,site_id integer references locations(id),room_id text references integration_rooms(room_id),x integer,y integer,kind text,layout_hash text,unique(site_id,x,y))');c.commit();rows=project(c);c.executemany('insert into integration_objects values(?,?,?,?,?,?,?)',rows);c.commit();verify(c);print('objects',len(rows),c.execute('select kind,count(*) from integration_objects group by kind').fetchall());print('clock',c.execute('select * from integration_clock').fetchall());c.execute('begin');c.execute("update locations set notes=json_set(notes,'$.tiles[20][19]',17) where id=134")
 try:project(c)
 except AssertionError:print('stale layout rejected')
 else:raise AssertionError('stale layout accepted')
 c.rollback();verify(c);print('rollback verified')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
