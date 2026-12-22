import sqlite3,json,hashlib,sys,subprocess,os,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src'),glob.glob(str(r/'unified_explore/src/brileta-*'))[0]]
from engine import ecology
from aevum.axiom.resolution import apply_awake_need_drift
from brileta.util.pathfinding import _astar
import numpy as np
sha=lambda b:hashlib.sha256(b).hexdigest()
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_access_policy/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('begin immediate');t,d=c.execute('select tick,day from integration_clock').fetchone();v=json.loads(c.execute('select payload from integration_access_projection').fetchone()[0]);raw=c.execute('select notes from locations where id=134').fetchone()[0];assert v['tick']==t and v['layout_hash']==sha(raw.encode());l=json.loads(raw);mask=np.isin(np.array(l['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16)
 for row in v['rows']:
  if row['actor']==142 and not row['permitted']:
   g=l['rooms'][row['room']];mask[g['x']:g['x']+g['w'],g['y']:g['y']+g['h']]=0
 path=[list(map(int,q)) for q in _astar(mask,(19,28),(19,20))];back=[list(map(int,q)) for q in _astar(mask,(19,20),(19,28))];assert path==v['paths']['142']['common'] and len(back)==8
 assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5
 ecology._move_subject(c,'actor',142,134);assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==134
 c.execute('insert into integration_position values(?,?,?,?,?)',(142,134,19,20,d));assert c.execute('select x,y from integration_position where actor_id=142').fetchone()==(19,20)
 ecology._move_subject(c,'actor',142,5);c.execute('delete from integration_position where actor_id=142');assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5
 nt=t+1;assert nt//48==d;c.execute('update integration_clock set tick=?',(nt,));b=json.loads(c.execute('select snapshot from integration_aevum').fetchone()[0]);apply_awake_need_drift(b,.5);b=json.dumps(b,sort_keys=True);c.execute('update integration_aevum set tick=?,snapshot=?,sha256=?',(nt,b,sha(b.encode())))
 snap,rng=c.execute('select snapshot,state from integration_aeon cross join integration_aeon_rng').fetchone();x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(snap),rng=json.loads(rng),tick=nt)),text=True));assert not x['results'];b=json.dumps(x['snapshot'],sort_keys=True);c.execute('update integration_aeon set tick=?,snapshot=?,sha256=?',(nt,b,sha(b.encode())));b=json.dumps(x['rng'],sort_keys=True);c.execute('update integration_aeon_rng set state=?,sha256=?',(b,sha(b.encode())))
 result=dict(actor=142,site=134,path=path,return_path=back,tick_before=t,tick_after=nt,final_location=5,access_policy=v['policy'],duration_configured=True);s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);s['access_roundtrip']=result;s['current_projection']['action_tick']=nt;s['current_projection']['plan_status']='invalidated';assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.execute('insert into integration_receipts values(?,?,?)',(f'access-roundtrip:{t}',d,'exploration'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit();print(json.dumps(result,indent=2))
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
