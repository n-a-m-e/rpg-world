import sqlite3,json,hashlib,sys,glob,subprocess
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path.insert(0,glob.glob(str(r/'unified_explore/src/brileta-*'))[0])
from brileta.util.pathfinding import _astar
def project(c):
 raw=c.execute('select notes from locations where id=134').fetchone()[0];h=hashlib.sha256(raw.encode()).hexdigest();l=json.loads(raw);rows=c.execute('select room_id,room_index,layout_hash,geometry from integration_rooms order by room_index').fetchall();assert len(rows)==len(l['rooms']);mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
 def room(q):
  hits=[rid for rid,i,hh,g in rows if (lambda a:a['x']<=q[0]<a['x']+a['w'] and a['y']<=q[1]<a['y']+a['h'])(json.loads(g))];assert len(hits)<=1;return hits[0] if hits else None
 for rid,i,hh,g in rows:
  assert hh==h and json.loads(g)==l['rooms'][i];a=json.loads(g)
  if a['room_type'] not in ('common_room','entry_hall','stairwell'):mask[a['x']:a['x']+a['w'],a['y']:a['y']+a['h']]=0
 start=(19,28);end=(19,20);path=[start]+[tuple(map(int,q)) for q in _astar(mask,start,end)];assert path[-1]==end;assert all(mask[q] for q in path);assert all(sum(abs(x-y) for x,y in zip(a,b))==1 for a,b in zip(path,path[1:]));assert not mask[24,20];assert not _astar(mask,start,(24,20));tick=c.execute('select tick from integration_clock').fetchone()[0];return dict(site=134,tick=tick,layout_hash=h,path=[list(q) for q in path],rooms=[room(q) for q in path],permission_policy='configured public rooms only',preview=True)
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:assert project(c)==json.loads(c.execute('select payload from integration_room_route').fetchone()[0]);print('fresh process identical route')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_rooms/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('create table integration_room_route(site integer primary key references locations(id),payload text not null)');v=project(c);c.execute('insert into integration_room_route values(?,?)',(134,json.dumps(v,sort_keys=True)));c.commit();print(json.dumps(v));c.execute('begin');c.execute("update integration_rooms set layout_hash='invalid' where room_index=0")
 try:project(c)
 except AssertionError:print('stale registry rejected')
 else:raise AssertionError('stale accepted')
 c.rollback();assert project(c)==v;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();print('integrity and rollback passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
