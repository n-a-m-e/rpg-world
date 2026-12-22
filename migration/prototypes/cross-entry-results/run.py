import sys,os,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'unified_explore/src/brileta-*'))[0]]
from engine import db,ecology,simulation
from brileta.util.pathfinding import _astar
sha=lambda b:hashlib.sha256(b).hexdigest()
def snap(f):
 with sqlite3.connect(f) as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();return sha('\n'.join(c.iterdump()).encode())
def act(f,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(f)
 with db.connect() as c:
  c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);e=s['exploration'];a=e['actor'];site=e['site'];parent=e['parent'];key=f'entry:{d}:{a}:{site}'
  if c.execute('select 1 from integration_receipts where event_key=?',(key,)).fetchone():return
  assert c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==parent
  layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0];assert sha(layout.encode())==e['layout_hash'];l=json.loads(layout);mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
  for room in l['rooms']:
   if room['room_type'] not in ['common_room','entry_hall','stairwell']:
    x,y,w,h=[room[k] for k in ['x','y','w','h']];mask[x:x+w,y:y+h]=0
  path=_astar(mask,(19,28),(19,20));assert len(path)==8
  ecology._move_subject(c,'actor',a,site)
  if crash:os._exit(78)
  old=(19,28)
  for q in path:
   assert mask[tuple(q)] and sum(abs(i-j) for i,j in zip(q,old))==1;old=tuple(q)
  c.execute('insert into integration_position values(?,?,?,?,?)',(a,site,*old,d));s['current_projection']['actors'][str(a)]=site;s['current_projection']['exploration']={'day':d,'actor':a,'site':site,'position':list(old),'path':[list(q) for q in path]};s['current_projection']['investigation_status']='last observation retained; current perception requires revalidation';s['current_projection']['status']='specialist plans require revalidation after movement';c.execute('insert into integration_receipts values(?,?,?)',(key,d,'entry'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.commit()
if len(sys.argv)>1:act(Path(sys.argv[1]),len(sys.argv)>2);sys.exit()
files=[p/'continuous.db',p/'recovered.db']
for f in files:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_cross_social/4.db') as a,sqlite3.connect(f) as b:a.backup(b)
before=snap(files[1]);act(files[0]);q=subprocess.run([sys.executable,__file__,str(files[1]),'crash']);assert q.returncode==78;assert snap(files[1])==before;subprocess.run([sys.executable,__file__,str(files[1])],check=True);after=snap(files[1]);assert snap(files[0])==after;act(files[1]);assert snap(files[1])==after
with sqlite3.connect(files[1]) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==134;assert c.execute('select site_id,x,y from integration_position where actor_id=142').fetchone()==(134,19,20);assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'))
result=dict(exploration=s['current_projection']['exploration'],political=s['current_projection']['political']['rivalries'],rollback=True,replay=True,duplicate_noop=True,sql_hash=after,economic_restore=json.loads(subprocess.check_output([sys.executable,str(r/'unified_feedback_replay/restore.py'),str(files[1])])));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
