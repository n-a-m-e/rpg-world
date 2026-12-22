import sys,os,sqlite3,json,hashlib,glob
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'unified_explore/src/brileta-*'))[0]]
from engine import db,simulation,ecology
from brileta.util.pathfinding import _astar
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_clock/continuous.db') as a,sqlite3.connect(f) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(f)
with db.connect() as c:
 c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);e=s['exploration'];site=e['site'];parent=e['parent'];actor=e['actor'];layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0];assert hashlib.sha256(layout.encode()).hexdigest()==e['layout_hash'];l=json.loads(layout)
 mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
 for room in l['rooms']:
  if room['room_type'] not in ['common_room','entry_hall','stairwell']:
   x,y,w,h=[room[k] for k in ['x','y','w','h']];mask[x:x+w,y:y+h]=0
 loc=lambda:c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]
 assert loc()==parent;path=_astar(mask,(19,28),(19,20));assert len(path)==8
 c.execute('create table if not exists integration_position(actor_id integer primary key references actors(id),site_id integer not null references locations(id),x integer,y integer,day integer)')
 ecology._move_subject(c,'actor',actor,site);assert loc()==site
 c.execute('insert into integration_position values(?,?,?,?,?)',(actor,site,19,28,d));c.commit()
steps=[]
for q in path:
 with db.connect() as c:
  c.execute('begin immediate');old=c.execute('select site_id,x,y from integration_position where actor_id=?',(actor,)).fetchone();assert c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]==old[0]==site;assert mask[tuple(q)] and sum(abs(a-b) for a,b in zip(q,old[1:]))==1
  c.execute('update integration_position set x=?,y=? where actor_id=?',(*q,actor));s['current_projection']['locations'][0]=site;s['current_projection']['interior_position']=list(q);s['current_projection']['plan_status']='invalidated: location changed';s['location']=site;c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit();steps.append(list(q))
with db.connect() as c:
 assert list(c.execute('select x,y from integration_position').fetchone())==steps[-1];assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();assert json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['current_projection']['interior_position']==steps[-1]
result=dict(day=d,actor=actor,parent=parent,site=site,steps=steps,integrity='ok',foreign_keys=0);(p/'results.json').write_text(json.dumps(result,indent=2));print(result)
