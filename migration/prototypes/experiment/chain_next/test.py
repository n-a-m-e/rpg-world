import sys,os,json,sqlite3,glob
from pathlib import Path
p=Path(__file__).parent;b=Path('/tmp/benchnew');root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),*[str(b/x) for x in ['Aevum-main/src','Maxim-main/src','loom-engine-main/python','The-Playing-God-main/src','genesis-main/src','text-adventures-for-mortals-main']],glob.glob('/tmp/rpgtest/questless-*')[0]+'/src']
from engine import db,simulation,craft,civilian,agriculture,religion,belief
from genesis.world.discovery import DiscoveryGraph
from genesis.world.properties import PropertyBook
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from aevum.character.decision import score_self_directed_action
from loom_engine.ruleset_ast import evaluate_action,make_context
from playing_god.core.world import World
from rpg_engine.trigger_engine import check_encounters
from questless import Simulation
cfg=b/'genesis-main/configs';g=DiscoveryGraph.from_file(cfg/'discoveries.json',PropertyBook.from_file(cfg/'properties.json'))
results=[]
for name,wood,seed in [('success',10,5),('missing',0,5),('failed_roll',10,2)]:
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'integration_trial/caerness.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 n=NAc();n.load(str(root/'seven_chain/positive.memory.json'),apply_decay=False)
 v=n.get_links_for_event('experiment')[0].predicted_value
 w=World(seed=1947,population=2);t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.;w.create_intervention(kind='dream',target_id=t.id,theme='charcoal craft',suggested_action='train',strength=1.);w.day=1;dream=w.resolve_interventions()[0]
 char={'needs':{'hunger':39,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]};acts=[{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'experiment','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}];scores=[score_self_directed_action(char,{'day':1,'hour':10},x) for x in acts];choice=max(scores,key=lambda x:x['score'])['action']
 r={'name':name,'dream':dream.noticed,'choice':choice,'memory_before':v}
 with db.connect() as c:
  day=simulation.current_day(c);loc=15;ent=civilian.create_enterprise(c,'Test charcoal workshop','merchant_house',location_id=loc,cash=100,owner_actor_id=99)
  outgood=c.execute("insert into market_goods(good_key,name,category,base_price,unit) values('test-charcoal','Test charcoal','material',2,'unit')").lastrowid
  if wood:agriculture._stock_upsert(c,ent,loc,4,wood,day)
  materials=['wood'] if wood else [];disc=g.match(materials,['fire']);r['discovery']=disc
  state={'epoch':0,'worldSeed':0,'entities':{'a':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20'},'dc':{'type':'literal','value':10},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};roll=evaluate_action(state,check,make_context(state,'a',seed));r['roll']=roll['roll'];success=bool(disc=='charcoal' and roll['degree']=='success' and choice=='experiment' and dream.noticed)
  if success:
   rid=craft.create_recipe(c,'test-charcoal','Charcoal',outgood);craft.add_recipe_input(c,rid,4,group_key='wood',units_per_batch=2);site=civilian.add_production_site(c,ent,outgood,capacity_per_30=300,efficiency=100,skilled_labor=100);craft.bind_recipe_to_site(c,site,rid);oid=craft.create_production_order(c,site,3,recipe_id=rid);craft.process_order(c,oid,day);due=c.execute('select next_review_day from craft_production_orders where id=?',(oid,)).fetchone()[0];simulation.advance_connection(c,due-day);r['order']=dict(c.execute('select status,completed_day from craft_production_orders where id=?',(oid,)).fetchone());r['consumed']=c.execute('select sum(quantity_consumed) from craft_input_reservations where order_id=?',(oid,)).fetchone()[0];r['produced']=c.execute('select sum(quantity) from craft_output_lots where order_id=?',(oid,)).fetchone()[0]
  r['day']=simulation.current_day(c);r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall())
  r['encounters']=[x['id'] for x in check_encounters({'player':{'location':'workshop','knowledge':[{'id':'charcoal'}] if success else []},'encounters':[{'id':'charcoal_lesson','location':'workshop','conditions':[{'type':'knows_fact','fact_id':'charcoal'}]}]})]
 r['memory_after']=n.observe(event_type='tool',event_signature='experiment',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if success else Valence.NEGATIVE,delta_seconds=1.).predicted_value
 n.save(str(p/(name+'.memory.json')),overwrite=True);results.append(r);print(r,flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
