import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src'),str(p.parent/'interdependence/loom-engine-main/python')]
from engine import db,simulation,health
from loom_engine.ruleset_ast import evaluate_action,make_context
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc,Valence
out={}
for branch in ['control','injured']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'expedition/20.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(p.parent/'interdependence/team-645.json'),apply_decay=False)
 with db.connect() as c:
  day=simulation.current_day(c);assert day==158
  if branch=='injured':health.add_condition(c,645,'injury','Expedition shoulder injury',severity=80,capacity_impact=80,pain_impact=40,recovery_rate_per_30=30,next_review_days=14)
  health.refresh_health_profile(c,645);timeline=[]
  for elapsed in [0,14,30,60]:
   delta=day+elapsed-simulation.current_day(c)
   if delta:simulation.advance_connection(c,delta)
   h=health.build_health_packet(c,645);cap=h['functional_capacity'];bonus=round(8*cap/100)
   state={'epoch':0,'worldSeed':0,'entities':{'645':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':f'1d20+{bonus}'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};wins=sum(evaluate_action(state,check,make_context(state,'645',seed))['degree']=='success' for seed in range(200))
   char={'needs':{'connection':57,'family_responsibility':50},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':57*cap/100,'family_duty':50},'recent_actions':[]};acts=[{'name':'expedition','action_type':'socialize','satisfies':{'connection':40}},{'name':'stay','action_type':'family_duty','satisfies':{'family_responsibility':40}}];scores={a['name']:score_self_directed_action(char,{'day':day+elapsed,'hour':10},a)['score'] for a in acts};timeline.append(dict(day=day+elapsed,health=h,bonus=bonus,wins=wins,scores=scores,choice=max(scores,key=scores.get)))
  out[branch]=dict(timeline=timeline,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
