import sys,os,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
import numpy as np
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'unified_explore/src/brileta-*'))[0],glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
from engine import db,ecology,simulation,belief
from brileta.util.pathfinding import _astar
from onesim.tom import note_perception
sha=lambda b:hashlib.sha256(b).hexdigest()
def snap(f):
 with sqlite3.connect(f) as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();return sha('\n'.join(c.iterdump()).encode())
def act(f,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(f)
 with db.connect() as c:
  c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);v=s['current_projection'];key=f'rejoin:{d}:142:645'
  if c.execute('select 1 from integration_receipts where event_key=?',(key,)).fetchone():return
  assert d==simulation.current_day(c);e=s['exploration'];a=e['actor'];site=e['site'];parent=e['parent'];pos=c.execute('select x,y from integration_position where actor_id=?',(a,)).fetchone();assert c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==site
  layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0];assert sha(layout.encode())==e['layout_hash'];l=json.loads(layout);mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
  for room in l['rooms']:
   if room['room_type'] not in ['common_room','entry_hall','stairwell']:
    x,y,w,h=[room[k] for k in ['x','y','w','h']];mask[x:x+w,y:y+h]=0
  path=_astar(mask,tuple(pos),(19,28));assert len(path)==8
  ecology._move_subject(c,'actor',a,parent);c.execute('delete from integration_position where actor_id=?',(a,))
  if crash:os._exit(79)
  loc=c.execute('select current_location_id from actors where id=645').fetchone()[0];assert loc==parent;name=c.execute('select name from locations where id=?',(loc,)).fetchone()[0]
  note_perception(v['investigation'],'645','Sable Pike',str(loc),name,'unknown','co-location proxy after exit',d,d)
  v['actors'][str(a)]=parent;v['exploration']={'day':d,'actor':a,'site':None,'position':None,'exit_path':[list(q) for q in path]};v['investigation_status']='refreshed using co-location proxy';v['perception_gate']={'day':d,'observer':a,'subject':645,'direct_observation_allowed':True,'reason':'same authoritative location; proxy only'};v['status']='specialist plans require revalidation after movement';c.execute('insert into integration_receipts values(?,?,?)',(key,d,'rejoin'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.commit()
if len(sys.argv)>1:act(Path(sys.argv[1]),len(sys.argv)>2);sys.exit()
files=[p/'continuous.db',p/'recovered.db']
for f in files:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_cross_perception/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
before=snap(files[1]);act(files[0]);q=subprocess.run([sys.executable,__file__,str(files[1]),'crash']);assert q.returncode==79;assert snap(files[1])==before;subprocess.run([sys.executable,__file__,str(files[1])],check=True);after=snap(files[1]);assert snap(files[0])==after;act(files[1]);assert snap(files[1])==after
with sqlite3.connect(files[1]) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert not c.execute('select * from integration_position where actor_id=142').fetchall();assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5
result=dict(projection=s['current_projection'],rollback=True,replay=True,duplicate_noop=True,sql_hash=after,economic_restore=json.loads(subprocess.check_output([sys.executable,str(r/'unified_feedback_replay/restore.py'),str(files[1])])));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
