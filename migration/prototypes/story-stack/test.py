import sys,os,glob,json,sqlite3,subprocess,random,dataclasses
from pathlib import Path
p=Path(__file__).parent; root=p.parent
G=lambda x:glob.glob('/tmp/rpgtest/'+x)[0]
sys.path[:0]=[str(root/'newtests/Caerness-master'),G('emergent*')+'/src',G('one-sim*')+'/sim',G('Ethosutra*')+'/src',G('questless*')+'/src',G('everfeld*'),G('brileta*'),'/tmp/benchnew/age-of-scribes-sse-main',*[f'/tmp/benchnew/{x}' for x in ['Aevum-main/src','Maxim-main/src','The-Playing-God-main/src','genesis-main/src','text-adventures-for-mortals-main']]]
from engine import db,simulation,belief,opportunity,religion,relationships,health
from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
from onesim.tom import note_perception,stale_belief
from rumor_engine import Rumor
from ethosutra.institutions.grammar import tally
from types import SimpleNamespace as NS
from questless import Simulation
from everfeld.dungeons import generate_dungeon_instance,DungeonTheme,DungeonDifficulty
from brileta.util.pathfinding import _astar
from playing_god.core.world import World
from genesis.world.discovery import DiscoveryGraph
from genesis.world.properties import PropertyBook
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from rpg_engine.trigger_engine import check_encounters
import numpy as np
physical=json.loads(subprocess.check_output([sys.executable,str(root/'witness_chain/physical.py')],env={**os.environ,'PYTHONPATH':G('bakerrrr*')}))
q=Simulation.from_scenario(Path(G('questless*'))/'scenarios/baseline.toml');q.step(14);q.shock('site_output',.4,25,'crop loss','farms');q.step(21); ct=next(x for x in q.contracts('open') if str(x.good)=='food'); print('contract',ct.id,flush=True)
biology=json.loads(subprocess.check_output([sys.executable,str(p/'biology.py')],env={**os.environ,'PYTHONPATH':G('primordial*')}))
results={}
for branch in ['clue','no_clue']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'navigation_chain/navigation.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest); r={}; n=NAc(); random.seed(7)
 with db.connect() as c:
  day=simulation.current_day(c)
  def event(kind,data,actor=99):return simulation.log_event(c,simulation.SimEvent(day,kind,kind,json.dumps(data,default=str),source_actor_id=actor,visibility='private'))
  def grant(key,actor,summary,reliability=1):
   cid=belief.ensure_claim(c,'story:'+key,summary); e=belief.add_claim_evidence(c,cid,evidence_kind='observation',summary=summary,reliability=reliability); belief.observe_claim(c,actor,cid,e);return cid
  pid=opportunity.create_proposal(c,140,'commission','trade','Investigate missing food shipment',target_actor_id=99,metadata={'external_contract':ct.id,'quantity':ct.qty,'reward':ct.reward});r['proposal']=pid
  rumor=Rumor('Someone might have taken the food', '140',(0,0),confidence_level=.9,rumor_id='fixture'); rumor=rumor.spread('140','99',mutation_chance=1);rumor.decay(4);r['rumor']=[rumor.content,rumor.confidence_level];grant('rumor',99,rumor.content,rumor.confidence_level)
  report=physical['reports'][0];grant('identity',99,'Witness alleges actor 140 was present',report['identity_confidence'])
  # One Sim perception: stale location until direct observation
  mind={};note_perception(mind,'140','Witness','tavern','Tavern','neutral','seen',0,day);r['stale']=stale_belief(mind,[('140','Witness')],lambda _: 'vault');r['surprise']=note_perception(mind,'140','Witness','vault','Vault','neutral','seen',1,day) if branch=='clue' else None
  # Actual generated tavern path, permission mask from prior access evaluation
  access=json.load(open(root/'access_chain/results.json'));layout=json.loads(c.execute('select notes from locations where id=?',(access['location'],)).fetchone()[0]);cost=np.isin(np.array(layout['tiles']).T,[8,14,20,21,22,49,50,57,58,59]).astype(np.int16);start=(layout['entry_x'],layout['entry_y']); nav=json.load(open(root/'navigation_chain/results.json'));goal=next(tuple(x['goal']) for x in nav['rows'] if x['actor']==99 and x['kind']=='storage');path=_astar(cost,start,goal);r['path_steps']=len(path);assert path
  d=generate_dungeon_instance('food-vault',DungeonTheme.EMBER_VAULT,DungeonDifficulty.NORMAL,42,day,['99']);r['dungeon_rooms']=len(d.rooms);event('dungeon_generated',{'rooms':[dataclasses.asdict(x) for x in d.rooms]})
  # Mystery rules are authored fixtures; clues are gated by branch and actual path result.
  state=build_demo_world();state.facts={k:Fact(id=k,proposition=v,source='scenario') for k,v in {'report':'Witness allegation exists','ledger':'Ledger records diversion','diversion':'Shipment was diverted'}.items()};state.inference_rules={'infer':FactInferenceRule(id='infer',premises={'report','ledger'},conclusion='diversion')};state.player_known_facts={'report'}
  if branch=='clue' and path:state.player_known_facts.add('ledger');grant('ledger',99,'Ledger records diversion')
  inferred=MysteryGraph.infer_events(state,state.player_id,1);r['inferred']=[x.fact_id for x in inferred]
  for x in inferred:grant(x.fact_id,99,'Shipment was diverted');event('inference',x.model_dump(mode='json'))
  # Ethosutra native voting on whether to commission a recovery expedition.
  group=NS(members=['99','140','142'],rules={'decision_rule':'majority'},roles={});soc=NS(agents={i:NS(alive=True) for i in group.members});votes={'99':'yes' if inferred else 'no','140':'yes','142':'no'};r['vote']=tally(soc,group,NS(votes=votes));
  if r['vote']=='adopted': opportunity.present_proposal(c,pid)
  event('council_vote',{'votes':votes,'result':r['vote']})
  w=World(seed=1947,population=2);t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.;w.create_intervention(kind='dream',target_id=t.id,theme='mastering fire',suggested_action='train',strength=1.);w.day=1;dream=w.resolve_interventions()[0];r['dream']=dream.noticed
  if dream.noticed:religion.set_affiliation(c,99,'hearth_rites',practice_intensity=60);religion.add_obligation(c,'Remember ancestors',obligation_kind='ritual',due_day=day+5,actor_id=99,tradition='hearth_rites')
  v=n.observe('action','investigate:140','result','clue',Valence.POSITIVE if inferred else Valence.NEGATIVE,1.).predicted_value;r['memory']=v
  for _ in range(19): v=n.observe('action','investigate:140','result','clue',Valence.POSITIVE if inferred else Valence.NEGATIVE,1.).predicted_value
  r['trained_memory']=v; r['trust_before']=relationships.relationship_view(c,99,140)['trust'];relationships.adjust_relationship(c,99,140,day,trust_delta=(v-.5)*10);r['trust_after']=relationships.relationship_view(c,99,140)['trust']
  r['biology']=biology
  if any(x['phase']=='SYMPTOMATIC' for x in biology): r['condition']=health.add_condition(c,142,'illness','Fictional fever',severity=30,capacity_impact=20,recovery_rate_per_30=20)

  char={'needs':{'hunger':39,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]};acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'experiment','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}];r['choice']=max([score_self_directed_action(char,{'day':day,'hour':10},x) for x in acts],key=lambda x:x['score'])['action']
  cfg=Path('/tmp/benchnew/genesis-main/configs');g=DiscoveryGraph.from_file(cfg/'discoveries.json',PropertyBook.from_file(cfg/'properties.json'));r['discovery']=g.match(['flint','wood'],[]) if r['choice']=='experiment' and dream.noticed else None
  if r['discovery']:grant('fire',99,'Flint and wood produce fire')
  known=[{'id':x} for x in r['inferred']]+([{'id':r['discovery']}] if r['discovery'] else []);r['encounters']=[x['id'] for x in check_encounters({'player':{'location':'vault','knowledge':known},'encounters':[{'id':'recovery','location':'vault','conditions':[{'type':'knows_fact','fact_id':'diversion'}]},{'id':'fire_lesson','location':'vault','conditions':[{'type':'knows_fact','fact_id':'fire'}]}]})];event('story_encounters',r['encounters']);simulation.advance_connection(c,7);r['day']=simulation.current_day(c);r['proposal_status']=c.execute('select status from opportunity_proposals where id=?',(pid,)).fetchone()[0];r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['fk']=len(c.execute('pragma foreign_key_check').fetchall())
 n.save(str(p/(branch+'.memory.json')),overwrite=True);results[branch]=r;print(branch,r,flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2,default=str))
