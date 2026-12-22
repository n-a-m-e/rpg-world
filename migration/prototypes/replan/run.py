import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src'),str(p/'popsim-main/src')]
from engine import db,simulation,health
from maxim.decisions.nac import NAc
from aevum.character.decision import score_self_directed_action
from popsim.planning import BoundedPlanner,PerceivedState
from popsim.people import new_person,goal
out=[]
for branch in ['control','injured']:
 os.environ['CAERNESS_DB_PATH']=str(p.parent/'health_adapt'/f'{branch}.db')
 with db.connect() as c:
  day=simulation.current_day(c);h=health.build_health_packet(c,645);cap=h['functional_capacity'];n=NAc();n.load(str(p.parent/'interdependence/team-645.json'),apply_decay=False);v=n.get_links_for_event('cooperate:140')[0].predicted_value
  char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v*cap/100,'family_duty':50},'recent_actions':[]};acts=[{'name':'expedition','action_type':'socialize','satisfies':{'connection':40}},{'name':'stay','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={a['name']:score_self_directed_action(char,{'day':day,'hour':10},a)['score'] for a in acts}
  for stock in [0,20]:
   person=new_person('645');person['condition'].update(nourishment=35,rest=100,health=round(cap));vals={'cash':16,'food':0,'raw':0,'position':'home','shop_stock':stock,'household_food':0,'social_partners':[],'worker':False,'route:shop':{'from':'home','to':'bakery','metres':1000,'open':True}};view=PerceivedState('645',0,person['condition'],{k:{'value':x,'tick':0,'source':'fixture','confidence':1} for k,x in vals.items()},[goal('645','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True});plan=BoundedPlanner().choose(view);out.append(dict(branch=branch,day=day,capacity=cap,memory=v,scores=scores,choice=max(scores,key=scores.get),stock=stock,plan=plan,integrity=c.execute('pragma integrity_check').fetchone()[0]))
(p/'results.json').write_text(json.dumps(out,indent=2));print([(x['branch'],x['capacity'],x['memory'],x['scores'],x['stock'],x['plan']['selected']['steps']) for x in out])
