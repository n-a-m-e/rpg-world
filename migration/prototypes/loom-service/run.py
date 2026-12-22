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
def verify(c):
 rows=[json.loads(x[0]) for x in c.execute('select payload from integration_loom_checks order by key')];assert rows
 for x in rows:
  q=x['request'];assert resolve(c,q['actor'],q['key'],q['bonus'],q['dc'])==x
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();return rows
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:print('fresh process',len(verify(c)))
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_candidates/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('create table integration_loom_checks(key text primary key,payload text not null)');candidates=json.loads(c.execute('select payload from integration_social_candidates').fetchone()[0]);a=next(x for x in candidates if x['kind']=='mediation');rows=[]
 for key,actor,bonus,dc in [('social-preview',a['actor'],4,15),('exploration-preview',142,3,12),('experiment-preview',645,2,10)]:
  x=resolve(c,actor,key,bonus,dc);c.execute('insert into integration_loom_checks values(?,?)',(key,json.dumps(x)));rows.append(x)
 assert verify(c);c.commit()
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
(p/'results.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
