import sqlite3,json,hashlib,sys,subprocess
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent
src=(r/'retest/src/talktown-master/drama.py').read_text();ns={};exec('\n'.join(l.replace('print ','print(',1)+')' if l.lstrip().startswith('print ') else l for l in src.splitlines()),ns)
class Person:
 def __init__(self,i):self.id=i;self.relationships={};self.friends=[]
 def dislikes(self,o):return self.relationships.get(o,0)<-10
 def __str__(self):return str(self.id)
def project(c):
 people={i:Person(i) for i, in c.execute('select id from actors')}
 rows=c.execute('select actor_a_id,actor_b_id,stance from relationships order by 1,2').fetchall()
 for a,b,s in rows:people[a].relationships[people[b]]=s
 for x in people.values():x.friends=[y for y,s in x.relationships.items() if s>20]
 rec=ns['StoryRecognizer'](N(town=N(residents=list(people.values())))); loc=dict(c.execute('select id,current_location_id from actors'))
 pairs=sorted({tuple(sorted(x.id for x in e.subjects)) for e in rec._excavate_rivalries()}); asym=sorted({tuple(x.id for x in e.subjects) for e in rec._excavate_asymmetric_friendships()})
 return dict(rivalries=pairs,asymmetric_friendships=asym,local_rivalries=[x for x in pairs if loc[x[0]]==loc[x[1]] and loc[x[0]] is not None],relationship_hash=hashlib.sha256(json.dumps(rows).encode()).hexdigest())
f=p/'world.db'
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  saved=json.loads(c.execute('select payload from integration_social_projection').fetchone()[0]);assert saved==json.loads(json.dumps(project(c)));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 print('fresh process projection verified');sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_social_refresh/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('begin immediate');d,t=c.execute('select day,tick from integration_clock').fetchone();before=project(c);c.execute('create table integration_social_projection(id integer primary key check(id=1),tick integer,payload text)');c.execute('insert into integration_social_projection values(1,?,?)',(t,json.dumps(before)));c.commit()
 # Counterfactual only: remove one rivalry and verify projection invalidation, then roll back.
 a,b=before['rivalries'][0];c.execute('begin immediate');c.execute('update relationships set stance=0 where actor_a_id=? and actor_b_id=?',(a,b));after=project(c);assert (a,b) not in after['rivalries'];assert after['relationship_hash']!=before['relationship_hash'];c.rollback();assert project(c)==before
 result=dict(day=d,tick=t,rivalries=len(before['rivalries']),asymmetric_friendships=len(before['asymmetric_friendships']),local_rivalries=len(before['local_rivalries']),counterfactual_pair=[a,b],invalidation=True,rollback=True)
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
