import sys,os,json,sqlite3,subprocess,glob,ast,types
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent; root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/rpgtest/simulation-main',str(p/'popsim-main/src')]
from engine import db,simulation,relationships,belief
from medsim.engine import headless
from popsim.planning import BoundedPlanner,PerceivedState
from popsim.people import new_person,goal
# Execute unchanged recognizer methods, converting legacy print syntax only.
src=(p/"talktown-master/drama.py").read_text(); ns={};exec("\n".join(line.replace("print ","print(",1)+")" if line.lstrip().startswith("print ") else line for line in src.splitlines()),ns)
class Person:
 def __init__(self,id):self.id=id;self.relationships={};self.friends=[]
 def dislikes(self,o):return self.relationships.get(o,0)<-10

def recognize(c):
 people={}
 for a,b,s in c.execute('select actor_a_id,actor_b_id,stance from relationships'):
  for i in (a,b):
   if i not in people:people[i]=Person(i)
  people[a].relationships[people[b]]=s
 for x in people.values():x.friends=[y for y,s in x.relationships.items() if s>20]
 r=ns['StoryRecognizer'](N(town=N(residents=list(people.values()))));return {k:[sorted(x.id for x in e.subjects) for e in getattr(r,k)()] for k in ['_excavate_rivalries','_excavate_asymmetric_friendships']}
def worker(mode,v):return json.loads(subprocess.check_output([sys.executable,str(p/'worker.py'),mode,str(v)]))
results={}
for label,rent,skill in [('low',.5,100),('high',2,1)]:
 w=headless(7,1379,3,fixed_rent=rent).w
 h=w.active_households(); mood=sum(x.unrest for x in h)/len(h); report=w.manor.reeve_report
 dest=p/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'campaign90/campaign.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c)
  def event(kind,data):return simulation.log_event(c,simulation.SimEvent(day,kind,kind,json.dumps(data,default=str),source_actor_id=99,visibility='private'))
  before=recognize(c); manor={'unrest':mood,'hungry':sum(x.hunger>.2 for x in h),'report':report,'events':len(w.events)}; event('manor_projection',manor)
  # Scenario mapping: more unrest makes investigation harder; cartography skill independently varied.
  spy=worker('spy',min(5,1+10*mood)); eid=event('investigation_result',spy)
  if spy['rewards'].get('intel_gathered'):
   claim=belief.ensure_claim(c,'manor-report:'+label,'Investigator obtained a manor report');ev=belief.add_claim_evidence(c,claim,evidence_kind='observation',summary=str(report),reliability=.8);belief.observe_claim(c,99,claim,ev)
  m=worker('map',skill);event('map_created',m)
  person=new_person('99');person['condition'].update(nourishment=35,rest=100)
  vals={'cash':16,'food':0,'raw':0,'position':'home','shop_stock':20,'household_food':0,'social_partners':[],'worker':False,'route:shop':{'from':'home','to':'bakery','metres':1000,'open':m['correct']}}
  view=PerceivedState('99',0,person['condition'],{k:{'value':v,'tick':0,'source':'fixture','confidence':1} for k,v in vals.items()},[goal('99','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
  plan=BoundedPlanner().choose(view);steps=[x['recipe'] for x in plan['selected']['steps']];event('character_plan',steps)
  social=worker('social',4 if spy['result']==1 else 1);eid=event('mediation',social);relationships.record_relationship_effect(c,140,99,day,source_kind='mediation',source_id=eid,summary=social['resolution'][0],stance_delta=8 if social['resolution'][0]=='full_success' else -4,trust_delta=5 if social['resolution'][0]=='full_success' else -2)
  after=recognize(c);event('drama_recognition',after)
  results[label]={'manor':manor,'spy':spy,'map':m,'plan':steps,'social':social,'drama_before':{k:len(v) for k,v in before.items()},'drama_after':{k:len(v) for k,v in after.items()},'integrity':c.execute('pragma integrity_check').fetchone()[0],'fk':len(c.execute('pragma foreign_key_check').fetchall())}
  print(label,results[label],flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
