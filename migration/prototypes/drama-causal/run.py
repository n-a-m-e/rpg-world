import sys,os,json,sqlite3,subprocess,glob,ast,types
from pathlib import Path
from types import SimpleNamespace as N
out=Path(__file__).parent; root=out.parent; p=root/"drama_stack"
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/rpgtest/simulation-main',str(p/'popsim-main/src')]
from engine import db,simulation,relationships,belief,ecology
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
for label,rent in [('low',.5),('high',2)]:
 dest=out/(label+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'campaign90/campaign.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  events=[]
  def event(kind,data,parent=None):
   eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),kind,kind,json.dumps({'parent':parent,'data':data},default=str),source_actor_id=99,visibility='private'));events.append({'id':eid,'kind':kind,'parent':parent,'data':data,'day':simulation.current_day(c)});return eid
  before=recognize(c)
  w=headless(7,1379,3,fixed_rent=rent).w;h=w.active_households();mood=sum(x.unrest for x in h)/len(h);report=w.manor.reeve_report
  eid=event('manor_report',{'unrest':mood,'report':report});
  # Policy: investigate only reported unrest, not hidden household state.
  if not any('grumbling' in x.lower() for x in report['lines']):
   event('no_investigation','report calm',eid);simulation.advance_connection(c,67)
  else:
   eid=event('investigation_order',{'reason':'reported grumbling'},eid)
   spy=worker('spy',2.5);simulation.advance_connection(c,7);eid=event('investigation_result',spy,eid)
   if spy['rewards'].get('intel_gathered'):
    claim=belief.ensure_claim(c,'manor-investigation:'+label,'Investigator obtained manor report');ev=belief.add_claim_evidence(c,claim,evidence_kind='observation',summary=str(report),reliability=.8);belief.observe_claim(c,99,claim,ev)
    m=worker('map',100);eid=event('map_created',m,eid)
    origin=c.execute('select current_location_id from actors where id=99').fetchone()[0]
    target=next((i for i, in c.execute('select id from locations where id!=? order by id',(origin,)) if ecology.find_route_path(c,origin,i)),None)
    person=new_person('99');person['condition'].update(nourishment=35,rest=100)
    vals={'cash':16,'food':0,'raw':0,'position':'home','shop_stock':20,'household_food':0,'social_partners':[],'worker':False,'route:shop':{'from':'home','to':'bakery','metres':1000,'open':m['correct'] and target is not None}}
    view=PerceivedState('99',0,person['condition'],{k:{'value':v,'tick':0,'source':'fixture','confidence':1} for k,v in vals.items()},[goal('99','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
    plan=BoundedPlanner().choose(view);steps=[x['recipe'] for x in plan['selected']['steps']];eid=event('character_plan',steps,eid)
    if steps and steps[0]=='travel' and target is not None:
     pid=ecology.start_travel(c,'actor',99,target);eid=event('travel_started',{'plan':pid,'origin':origin,'target':target},eid)
     for _ in range(60):
      simulation.advance_connection(c,1);status=c.execute('select status from travel_plans where id=?',(pid,)).fetchone()[0]
      if status not in ('active','stalled'):break
     loc=c.execute('select current_location_id from actors where id=99').fetchone()[0];eid=event('travel_result',{'status':status,'location':loc},eid)
     if loc==target:
      social=worker('social',4);eid=event('mediation',social,eid);relationships.record_relationship_effect(c,140,99,simulation.current_day(c),source_kind='mediation',source_id=eid,summary=social['resolution'][0],stance_delta=8,trust_delta=5)
  after=recognize(c);event('drama_recognition',{k:{'before':len(before[k]),'after':len(after[k]),'new': [x for x in after[k] if x not in before[k]],'resolved':[x for x in before[k] if x not in after[k]]} for k in before},events[-1]['id'])
  results[label]={'events':events,'integrity':c.execute('pragma integrity_check').fetchone()[0],'fk':len(c.execute('pragma foreign_key_check').fetchall())};print(label, json.dumps(results[label]),flush=True)
(out/'results.json').write_text(json.dumps(results,indent=2))
