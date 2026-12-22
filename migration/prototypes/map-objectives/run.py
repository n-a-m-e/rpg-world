import sqlite3,json,hashlib,sys,glob,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path.insert(0,glob.glob(str(r/'injury_mystery/src/emergent*/src'))[0])
from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
def digest(c):return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
def derive(c):
 day,tick=c.execute('select day,tick from integration_clock').fetchone();out=[]
 for mid,actor,raw in c.execute('select id,actor,payload from integration_received_maps order by id'):
  d=json.loads(raw);b=c.execute('select stance,confidence from actor_beliefs where actor_id=? and claim_id=?',(actor,d['claim'])).fetchone()
  if not b or b[0]!='accepts':continue
  if c.execute('select count(*) from integration_object_knowledge where actor_id=?',(actor,)).fetchone()[0]:raise ValueError('direct knowledge requires room-specific reconciliation')
  w=build_demo_world();w.facts={k:Fact(id=k,proposition=v,source='campaign') for k,v in {'report':f'Received map {mid}: {d["recorded"]}','secondhand':'Map is secondhand','verify':'Verify reported room coordinates'}.items()};w.inference_rules={'verify':FactInferenceRule(id='verify',premises={'report','secondhand'},conclusion='verify')};w.player_known_facts={'report','secondhand'};assert [e.fact_id for e in MysteryGraph.infer_events(w,w.player_id,tick)]==['verify'];out.append((mid,actor,json.dumps(dict(day=day,tick=tick,room=d['room'],coordinates=d['recorded'],claim=d['claim'],status='pending',confidence=b[1]),sort_keys=True)))
 return out
def apply(c):
 rows=derive(c)
 for row in rows:c.execute('insert or ignore into integration_map_objectives values(?,?,?)',row)
 return rows
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  h=digest(c);assert len(apply(c))==2;assert digest(c)==h;print('fresh process unchanged')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_received_maps/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_map_objectives(map_id text primary key references integration_received_maps(id),actor integer references actors(id),payload text not null)');c.commit();h=digest(c);c.execute('begin immediate');rows=apply(c);assert len(rows)==2;c.rollback();assert digest(c)==h;print('rollback exact');c.execute('begin immediate');assert apply(c)==rows;c.commit();h=digest(c);assert apply(c)==rows and digest(c)==h;c.commit();c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id=908");assert len(derive(c))==1;c.rollback();assert digest(c)==h;assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(rows);print('integrity passed; rejected belief excluded from new inference')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
