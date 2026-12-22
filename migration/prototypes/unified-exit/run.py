import sys,os,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'unified_explore/src/brileta-*'))[0]]
from engine import db,ecology
from brileta.util.pathfinding import _astar

def act(f,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(f)
 with db.connect() as c:
  c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);e=s['exploration'];a=e['actor'];site=e['site'];parent=e['parent'];pos=c.execute('select x,y from integration_position where actor_id=?',(a,)).fetchone();loc=c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  if pos is None:
   assert loc==parent;return
  assert loc==site
  layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0];assert hashlib.sha256(layout.encode()).hexdigest()==e['layout_hash'];l=json.loads(layout);mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
  for room in l['rooms']:
   if room['room_type'] not in ['common_room','entry_hall','stairwell']:
    x,y,w,h=[room[k] for k in ['x','y','w','h']];mask[x:x+w,y:y+h]=0
  path=_astar(mask,tuple(pos),(19,28));assert len(path)==8
  old=tuple(pos)
  for q in path:
   assert mask[tuple(q)] and sum(abs(i-j) for i,j in zip(q,old))==1;old=q
   c.execute('update integration_position set x=?,y=? where actor_id=?',(*q,a))
  ecology._move_subject(c,'actor',a,parent)
  if crash:os._exit(74)
  c.execute('delete from integration_position where actor_id=?',(a,));s['location']=parent;s['current_projection']['locations'][0]=parent;s['current_projection']['interior_position']=None;s['current_projection']['plan_status']='invalidated: location changed';s['exit']={'day':d,'actor':a,'site':site,'parent':parent,'path':[list(q) for q in path]};c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
def snap(f):
 with sqlite3.connect(f) as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
if len(sys.argv)>1:act(Path(sys.argv[1]),len(sys.argv)>2);sys.exit()
files=[p/'continuous.db',p/'recovered.db']
for f in files:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_movement/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
before=snap(files[1]);act(files[0]);q=subprocess.run([sys.executable,__file__,str(files[1]),'crash']);assert q.returncode==74;assert snap(files[1])==before;subprocess.run([sys.executable,__file__,str(files[1])],check=True);assert snap(files[0])==snap(files[1]);after=snap(files[1]);act(files[1]);assert snap(files[1])==after
with sqlite3.connect(files[1]) as c:s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5;assert not c.execute('select * from integration_position').fetchall()
result={'exit':s['exit'],'rollback':True,'full_sql_dump_equal':True,'duplicate_noop':True,'integrity':'ok','foreign_keys':0,'sha256':after};(p/'results.json').write_text(json.dumps(result,indent=2));print(result)
