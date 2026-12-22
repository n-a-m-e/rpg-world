import sys,os,json,sqlite3,subprocess,hashlib,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent;sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'interdependence/loom-engine-main/python')]
from engine import db,simulation,belief
from loom_engine.ruleset_ast import evaluate_action,make_context
import numpy as np
sys.path.insert(0,glob.glob(str(p/'src/brileta-*'))[0])
from brileta.util.pathfinding import _astar
layout=json.loads(subprocess.check_output([sys.executable,str(p/'layout.py')]))
raw=json.dumps(layout,sort_keys=True)
base=np.isin(np.array(layout['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
for rr in layout['rooms']:
 if rr['room_type'] not in ['common_room','entry_hall','stairwell']:
  x,y,w,h=[rr[k] for k in ['x','y','w','h']];base[x:x+w,y:y+h]=0
out=[]
for skill in [1,100]:
 dest=p/f'{skill}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_evidence/1.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 m=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),'map',str(skill)]))
 with db.connect() as c:
  c.execute('begin immediate');d,payload,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(payload);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  loc=c.execute('select current_location_id from actors where id=142').fetchone()[0];assert loc==s['location'];site=c.execute('insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)',('Mornlight inn','site',loc,raw)).lastrowid
  path=[];position=None;degree=None
  if m['correct']:
   path=_astar(base,(19,28),(19,20));assert path and all(base[tuple(q)] for q in path);position=[19,20]
   state={'epoch':0,'worldSeed':0,'entities':{'142':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20+8'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};degree=evaluate_action(state,check,make_context(state,'142',5))['degree']
  result=dict(day=d,actor=142,parent=loc,site=site,map=m,path=path,position=position,check=degree,layout_hash=hashlib.sha256(raw.encode()).hexdigest());eid=simulation.log_event(c,simulation.SimEvent(d,'interior_exploration','Interior exploration',json.dumps(result),source_actor_id=142,location_id=loc,visibility='private'));result['event']=eid;s['exploration']=result;c.execute('insert into integration_receipts values(?,?,?)',(f'exploration:{d}',d,'exploration'));c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),));c.commit()
 with db.connect() as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();assert json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])==json.loads(json.dumps(s));assert c.execute('select notes from locations where id=?',(site,)).fetchone()[0]==raw;assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==h;assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==loc;result['reload']=True
 out.append(result)
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
