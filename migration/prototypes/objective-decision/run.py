import sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path.insert(0,str(r/'retest/src/Aevum-main/src'))
from aevum.character.decision import score_self_directed_action
sha=lambda b:hashlib.sha256(b.encode()).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()))
def derive(c):
 actor,day,tick,raw,h=c.execute('select * from integration_aevum').fetchone();assert sha(raw)==h;assert (day,tick)==c.execute('select day,tick from integration_clock').fetchone();ch=json.loads(raw)
 actions=[dict(name='family',action_type='family_duty',satisfies={'family_responsibility':40}),dict(name='meal',action_type='prepare',satisfies={'hunger':23}),dict(name='rest',action_type='sleep',satisfies={'fatigue':40})]
 for mid,payload in c.execute('select map_id,payload from integration_map_objectives where actor=? order by map_id',(actor,)):
  o=json.loads(payload);b=c.execute('select stance from actor_beliefs where actor_id=? and claim_id=?',(actor,o['claim'])).fetchone()
  if o['status']=='pending' and b and b[0]=='accepts':actions.append(dict(name=mid,action_type='train',satisfies={'training_drive':40}))
 scores={a['name']:score_self_directed_action(ch,{'day':day,'hour':tick%48/2},a) for a in actions};selected=max(scores,key=lambda k:scores[k]['score']);return dict(actor=actor,day=day,tick=tick,snapshot_hash=h,scores=scores,selected=selected)
def apply(c):
 x=derive(c);b=json.dumps(x,sort_keys=True);c.execute('insert or ignore into integration_objective_decisions values(?,?,?)',(x['actor'],x['tick'],b));assert c.execute('select payload from integration_objective_decisions where actor=? and tick=?',(x['actor'],x['tick'])).fetchone()[0]==b;return x
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  h=digest(c);apply(c);assert digest(c)==h;print('fresh process unchanged')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_map_objectives/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');c.execute('create table integration_objective_decisions(actor integer references actors(id),tick integer,payload text not null,primary key(actor,tick))');c.commit();h=digest(c);c.execute('begin immediate');x=apply(c);c.rollback();assert digest(c)==h;assert apply(c)==x;c.commit();h=digest(c);assert apply(c)==x and digest(c)==h;c.commit();c.execute('begin immediate');c.execute("update actor_beliefs set stance='rejects' where actor_id=645 and claim_id in (908,909)");y=derive(c);assert len(y['scores'])==3;c.rollback();assert digest(c)==h;assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(json.dumps(x,indent=2));print('rollback, duplicate, rejected belief exclusion passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
