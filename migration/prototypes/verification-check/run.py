import sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,str(r/'interdependence/loom-engine-main/python'))
from loom_engine.ruleset_ast import evaluate_action,make_context
sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
def resolve(c,actor,key,bonus,dc):
 day,tick=c.execute('select day,tick from integration_clock').fetchone();loc=c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()
 if loc is None:raise ValueError('unknown actor')
 request=dict(actor=actor,key=key,bonus=bonus,dc=dc,day=day,tick=tick,location=loc[0]);seed=int(sha(json.dumps(request,sort_keys=True))[:8],16)
 state={'epoch':tick,'worldSeed':seed,'entities':{str(actor):{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonus}'},'dc':{'type':'literal','value':dc},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
 v=evaluate_action(state,check,make_context(state,str(actor),seed));return dict(request=request,seed=seed,roll=v['roll'],degree=v['degree'])

f=p/'world.db'
def apply(c):
 day,tick=c.execute('select day,tick from integration_clock').fetchone()
 actor,raw=c.execute('select actor,payload from integration_objective_decisions where tick=?',(tick,)).fetchone();d=json.loads(raw);mid=d['selected'];o=json.loads(c.execute('select payload from integration_map_objectives where map_id=? and actor=?',(mid,actor)).fetchone()[0]);assert o['status']=='pending';assert c.execute('select stance from actor_beliefs where actor_id=? and claim_id=?',(actor,o['claim'])).fetchone()==('accepts',)
 key=f'verification:{actor}:{mid}:{tick}';x=resolve(c,actor,key,3,12);x['objective']=mid;x['claim']=o['claim'];x['coordinates']=o['coordinates'];x['effect']='preview only';b=json.dumps(x,sort_keys=True);c.execute('insert or ignore into integration_loom_checks values(?,?)',(key,b));assert c.execute('select payload from integration_loom_checks where key=?',(key,)).fetchone()[0]==b;return x
def digest(c):return sha('\n'.join(c.iterdump()))
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  h=digest(c);print(apply(c));assert digest(c)==h
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_objective_decision/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');h=digest(c);c.execute('begin immediate');x=apply(c);c.rollback();assert digest(c)==h;c.execute('begin immediate');assert apply(c)==x;c.commit();h=digest(c);assert apply(c)==x and digest(c)==h;c.commit();assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(json.dumps(x,indent=2));print('rollback, replay, duplicate, integrity passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
