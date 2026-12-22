import sys,os,json,sqlite3,dataclasses
from pathlib import Path
p=Path(__file__).parent; base=Path('/tmp/benchnew')
sys.path[:0]=['/mnt/data/newtests/Caerness-master',*[str(base/x) for x in ['Aevum-main/src','Maxim-main/src','loom-engine-main/python','The-Playing-God-main/src','genesis-main/src','text-adventures-for-mortals-main']]]
from engine import db,belief,simulation
from playing_god.core.world import World
from genesis.world.discovery import DiscoveryGraph
from genesis.world.properties import PropertyBook
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from loom_engine.ruleset_ast import evaluate_action,make_context
from loom_engine.narration_contract import is_narration_grounded
from rpg_engine.trigger_engine import check_encounters
cfg=base/'genesis-main/configs'; g=DiscoveryGraph.from_file(cfg/'discoveries.json',PropertyBook.from_file(cfg/'properties.json'))
results=[]
for name,strength,positive,materials in [('weak',.1,True,['flint','wood']),('negative',1.,False,['flint','wood']),('positive',1.,True,['flint','wood']),('missing_material',1.,True,['flint']),('positive_replay',1.,True,['flint','wood'])]:
 dest=p/(name+'.db'); dest.unlink(missing_ok=True)
 with sqlite3.connect('/mnt/data/integration_trial/caerness.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 w=World(seed=1947,population=2); t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.
 w.create_intervention(kind='dream',target_id=t.id,theme='mastering fire',suggested_action='train',strength=strength);w.day=1; response=w.resolve_interventions()[0]
 n=NAc()
 for i in range(20): link=n.observe(event_type='tool',event_signature='experiment',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if positive else Valence.NEGATIVE,delta_seconds=1.)
 v=link.predicted_value
 char={'needs':{'hunger':39,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]}
 acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
 if response.noticed:acts.append({'name':'experiment','action_type':'train','satisfies':{'hunger':40},'tags':['risk']})
 scores=[score_self_directed_action(char,{'day':1,'hour':10},x) for x in acts]; choice=max(scores,key=lambda x:x['score'])['action']
 discovery=g.match(materials,[]) if choice=='experiment' else None
 r=dict(name=name,noticed=response.noticed,interpretation=response.interpretation,memory=v,scores=scores,choice=choice,discovery=discovery)
 with db.connect() as c:
  day=simulation.current_day(c); actor=99
  def event(kind,detail):return simulation.log_event(c,simulation.SimEvent(day,kind,kind,json.dumps(detail),source_actor_id=actor,visibility='private'))
  if response.noticed:event('external_dream',{'theme':'mastering fire','interpretation':response.interpretation})
  knowledge=[]
  if discovery:
   state={'epoch':0,'worldSeed':0,'entities':{'a':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20'},'dc':{'type':'literal','value':10},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}}
   out=evaluate_action(state,check,make_context(state,'a',5)); r['loom']={k:out[k] for k in ['degree','roll','natural']}; success=out['degree']=='success'
   if success:
    eid=event('external_discovery',{'discovery':discovery,'roll':out['roll']});cid=belief.ensure_claim(c,'experiment:fire','Flint and wood can produce fire',authoritative_event_id=eid);ev=belief.add_claim_evidence(c,cid,evidence_kind='observation',summary='Successful experiment',reliability=1.); bs=belief.observe_claim(c,actor,cid,ev);r['belief']=dataclasses.asdict(bs);knowledge=[{'id':discovery}]
   r['grounded']=is_narration_grounded(f'You roll {out["roll"]}.',[out['roll']]);r['fabricated_rejected']=not is_narration_grounded('You roll 99.',[out['roll']])
  else:success=False
  if choice=='experiment':r['updated_memory']=n.observe(event_type='tool',event_signature='experiment',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.).predicted_value
  data={'player':{'location':'workshop','knowledge':knowledge},'encounters':[{'id':'fire_lesson','location':'workshop','conditions':[{'type':'knows_fact','fact_id':'fire'}]}]};r['encounters']=[x['id'] for x in check_encounters(data)];
  if r['encounters']:event('external_encounter',r['encounters'])
  r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall())
 n.save(str(p/(name+'.memory.json')),overwrite=True);results.append(r);print(json.dumps(r),flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
