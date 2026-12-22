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
results=[]
for skill in [1,4]:
 dest=p/f'{skill}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_cross_refresh/world.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  before=recognize(c);pairs=[x for x in sorted(before) if loc(x[0])==loc(x[1]) and loc(x[0]) is not None];assert pairs;pair=pairs[0];a,b=pair
  # Choose an actual local rivalry, not a fabricated relationship.
  char={'needs':{'connection':65,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':50,'family_duty':50},'recent_actions':[]};acts=[{'name':'resolve','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={x['name']:score_self_directed_action(char,{'day':d,'hour':10},x)['score'] for x in acts};assert max(scores,key=scores.get)=='resolve'
  social=json.loads(subprocess.check_output([sys.executable,str(r/'retest/worker.py'),'social',str(skill)]));success=social['resolution'][0]=='full_success';eid=simulation.log_event(c,simulation.SimEvent(d,'rivalry_resolution','rivalry_resolution',json.dumps(social),source_actor_id=a,visibility='private'))
  c.execute('insert into integration_receipts values(?,?,?)',(f'rivalry:{a}:{b}:{d}',d,'rivalry_resolution'))
  if success:
   for x,y in [pair,pair[::-1]]:relationships.record_relationship_effect(c,x,y,d,source_kind='mediation',source_id=eid,summary=social['resolution'][1],stance_delta=8,trust_delta=5)
  after=recognize(c);n=NAc();old=c.execute('select memory from integration_actor_memory where actor_id=?',(a,)).fetchone();mp=p/f'{skill}.json';mp.write_bytes(old[0]) if old else None;n.load(str(mp),apply_decay=False) if old else None;v=n.observe(event_type='social',event_signature=f'rivalry:{b}',outcome_type='result',outcome_signature='resolution',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.).predicted_value;n.save(str(p/f'{skill}.json'),overwrite=True);mem=(p/f'{skill}.json').read_bytes();c.execute('create table if not exists integration_actor_memory(actor_id integer primary key references actors(id), memory blob, sha256 text)');assert a!=142;c.execute('insert or replace into integration_actor_memory values(?,?,?)',(a,mem,hashlib.sha256(mem).hexdigest()));result=dict(skill=skill,day=d,pair=pair,location=loc(a),scores=scores,social=social,before=len(before),after=len(after),resolved=sorted(before-after),expectation=v);s['current_projection']['political']={'rivalries':sorted(after),'last_encounter':result};c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),));c.commit()
 with db.connect() as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();m,h2=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(a,)).fetchone();assert hashlib.sha256(m).hexdigest()==h2;assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==h;assert recognize(c)==after;result['reload']=True;result['economic_restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_feedback_replay/restore.py'),str(dest)]));assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==hh for k,hh in c.execute('select key,sha256 from integration_projection_registry'))
 results.append(result);print(json.dumps(result),flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
