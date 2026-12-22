import sys,os,json,sqlite3,subprocess
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent
sys.path[:0]=[str(p/'src/Caerness-master'),str(p/'src/Maxim-main/src'),str(p/'src/Aevum-main/src')]
from engine import db,simulation,relationships
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
src=(p/'src/talktown-master/drama.py').read_text();ns={};exec('\n'.join(l.replace('print ','print(',1)+')' if l.lstrip().startswith('print ') else l for l in src.splitlines()),ns)
class Person:
 def __init__(self,id):self.id=id;self.relationships={};self.friends=[]
 def dislikes(self,o):return self.relationships.get(o,0)<-10
def recognize(c):
 people={}
 for a,b,s in c.execute('select actor_a_id,actor_b_id,stance from relationships'):
  for i in (a,b):people.setdefault(i,Person(i))
  people[a].relationships[people[b]]=s
 for x in people.values():x.friends=[y for y,s in x.relationships.items() if s>20]
 r=ns['StoryRecognizer'](N(town=N(residents=list(people.values()))));return {tuple(sorted(x.id for x in e.subjects)) for e in r._excavate_rivalries()}
results={}
for label in ['experienced','novice']:
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'chain_next/trade.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(p/(label+'.json')),apply_decay=False);v=n.get_links_for_event('manor_mediation')[0].predicted_value
 with db.connect() as c:
  day=simulation.current_day(c);before=recognize(c);pair=(437,486);assert pair in before
  char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'family_duty':50},'recent_actions':[]}
  actions=[{'name':'mediate','action_type':'socialize','satisfies':{'connection':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
  scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in actions};choice=max(scores,key=scores.get)
  social=None
  if choice=='mediate':
   social=json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),'social','4']))
   if social['resolution'][0]=='full_success':
    eid=simulation.log_event(c,simulation.SimEvent(day,'mediation','mediation',json.dumps(social),source_actor_id=99,visibility='private'))
    for a,b in [pair,pair[::-1]]:relationships.record_relationship_effect(c,a,b,day,source_kind='mediation',source_id=eid,summary=social['resolution'][1],stance_delta=8,trust_delta=5)
  after=recognize(c);results[label]=dict(value=v,scores=scores,choice=choice,social=social,before=len(before),after=len(after),resolved=sorted(before-after),new=sorted(after-before),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
  print(label,results[label],flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
