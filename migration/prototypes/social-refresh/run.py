import sys,os,json,sqlite3,subprocess,hashlib
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent;sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src','Aevum-main/src']]
from engine import db,simulation,relationships
from maxim.decisions.nac import NAc,Valence
from aevum.character.decision import score_self_directed_action
src=(r/'retest/src/talktown-master/drama.py').read_text();ns={};exec('\n'.join(l.replace('print ','print(',1)+')' if l.lstrip().startswith('print ') else l for l in src.splitlines()),ns)
class Person:
 def __init__(self,id):self.id=id;self.relationships={};self.friends=[]
 def dislikes(self,o):return self.relationships.get(o,0)<-10
def recognize(c):
 people={}
 for a,b,s in c.execute('select actor_a_id,actor_b_id,stance from relationships'):
  for i in (a,b):people.setdefault(i,Person(i))
  people[a].relationships[people[b]]=s
 for x in people.values():x.friends=[y for y,s in x.relationships.items() if s>20]
 return {tuple(sorted(x.id for x in e.subjects)) for e in ns['StoryRecognizer'](N(town=N(residents=list(people.values()))))._excavate_rivalries()}

with sqlite3.connect(r/'unified_family_social/world.db') as a,sqlite3.connect(p/'world.db') as c:a.backup(c)
with sqlite3.connect(p/'world.db') as c:
 c.execute('begin immediate');d,t=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);pairs=sorted(recognize(c));loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0];local=[pair for pair in pairs if loc(pair[0])==loc(pair[1])];assert (140,645) not in pairs
 result=dict(day=d,tick=t,rivalries=pairs,local_rivalries=local,family_pair=[140,645],family_is_rivalry=False);s['social_refresh_313']=result;assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
with sqlite3.connect(p/'world.db') as c:assert sorted(recognize(c))==pairs
print(json.dumps(result,indent=2));(p/'results.json').write_text(json.dumps(result,indent=2))
