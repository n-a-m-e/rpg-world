import sqlite3,json,hashlib,sys,glob,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path.insert(0,glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0])
from onesim.perception import split
sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()))
def derive(c):
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['access_roundtrip'];a=s['actor'];t=s['tick_before'];key=f'access-roundtrip:{t}';d,kind=c.execute('select day,result from integration_receipts where event_key=?',(key,)).fetchone();assert kind=='exploration';raw=c.execute('select notes from locations where id=?',(s['site'],)).fetchone()[0];h=sha(raw);rooms=c.execute('select room_id,geometry,layout_hash from integration_rooms where site_id=?',(s['site'],)).fetchall();assert all(q[2]==h for q in rooms);objects=c.execute('select object_id,room_id,kind,layout_hash from integration_objects where site_id=? order by object_id',(s['site'],)).fetchall();assert all(q[3]==h for q in objects);locs={q[0]:q[1] for q in objects};visited=set()
 for x,y in s['path']+s['return_path']:
  for rid,g,_ in rooms:
   g=json.loads(g)
   if g['x']<=x<g['x']+g['w'] and g['y']<=y<g['y']+g['h']:visited.add(rid)
 seen=set();table={'sight':{q[0]:[] for q in rooms},'earshot':{}}
 for room in sorted(visited):seen.update(split(list(locs),room,locs,table)[0])
 return [(a,oid,key,d,s['tick_after'],rid,k,h) for oid,rid,k,_ in objects if oid in seen],visited,len(objects)
def apply(c):
 rows,visited,total=derive(c)
 for row in rows:c.execute('insert or ignore into integration_object_knowledge values(?,?,?,?,?,?,?,?)',row)
 assert c.execute('select * from integration_object_knowledge order by object_id').fetchall()==rows
 return len(rows),sorted(visited),total
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  before=digest(c);print('fresh restore',apply(c));assert digest(c)==before
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_objects/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_object_knowledge(actor_id integer references actors(id),object_id text references integration_objects(object_id),receipt text references integration_receipts(event_key),day integer,tick integer,room_id text references integration_rooms(room_id),kind text,layout_hash text,primary key(actor_id,object_id,receipt))');c.commit();before=digest(c);c.execute('begin immediate');print('trial',apply(c));c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');print('committed',apply(c));c.commit();after=digest(c);apply(c);assert digest(c)==after;print('duplicate no-op');assert not c.execute('select * from integration_object_knowledge where actor_id!=142').fetchall();print('other actors no knowledge granted');assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print('integrity passed');print(c.execute('select kind,count(*) from integration_object_knowledge group by kind').fetchall())
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
