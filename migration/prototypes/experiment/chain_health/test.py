import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent; root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),'/tmp/benchnew/Maxim-main/src','/tmp/benchnew/Aevum-main/src','/tmp/benchnew/loom-engine-main/python','/tmp/benchnew/The-Playing-God-main/src']
from engine import db,simulation,health,psych,religion
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from aevum.character.decision import score_self_directed_action
from loom_engine.ruleset_ast import evaluate_action,make_context
from playing_god.core.world import World
out=[]
for name,seed,strength in [('success',5,1.),('injury',2,1.),('missed',5,.1)]:
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(root/'chain_next/success.memory.json'),apply_decay=False)
 w=World(seed=1947,population=2);t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.;w.create_intervention(kind='dream',target_id=t.id,theme='dangerous expedition',suggested_action='train',strength=strength);w.day=1;dream=w.resolve_interventions()[0]
 def choose(h):
  v=n.get_links_for_event('experiment')[0].predicted_value
  char={'needs':{'hunger':h,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]};acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'expedition','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}];return max([score_self_directed_action(char,{'day':1,'hour':10},x) for x in acts],key=lambda x:x['score'])['action']
 r={'name':name,'noticed':dream.noticed,'choice':choose(39),'before':n.get_links_for_event('experiment')[0].predicted_value}
 with db.connect() as c:
  day=simulation.current_day(c);r['start_day']=day
  if dream.noticed and r['choice']=='expedition':
   state={'epoch':0,'worldSeed':0,'entities':{'a':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20'},'dc':{'type':'literal','value':10},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};roll=evaluate_action(state,check,make_context(state,'a',seed));r['roll']=roll['roll'];success=roll['degree']=='success'
   if not success:
    cid=health.add_condition(c,99,'injury','Expedition injury',severity=80,capacity_impact=50,pain_impact=40,recovery_rate_per_30=30,next_review_days=14,metadata={'can_leave_disability':True});psych.record_psychological_stressor(c,99,'trauma',burden=80,source_kind='expedition',source_ref_kind='health_condition',source_ref_id=cid)
   r['after']=n.observe(event_type='tool',event_signature='experiment',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.).predicted_value
  r['next_choice']=choose(39)
  r['timeline']=[]
  for target in [0,14,30,60]:
   simulation.advance_connection(c,day+target-simulation.current_day(c)) if target else None
   r['timeline'].append({'day':simulation.current_day(c),'conditions':[dict(x) for x in c.execute("select label,severity,status from health_conditions where actor_id=99")],'psych':[dict(x) for x in c.execute('select condition_family,severity,status from psychological_conditions where actor_id=99')],'disabilities':[dict(x) for x in c.execute('select label,status from disabilities where actor_id=99')]})
  r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall())
 n.save(str(p/(name+'.memory.json')),overwrite=True);out.append(r);print(json.dumps(r),flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
