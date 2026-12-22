import sys,glob,os,json,sqlite3,time
from pathlib import Path
p=Path(__file__).parent; root=p.parent
q=Path(glob.glob('/tmp/rpgtest/questless-*')[0]); h=glob.glob('/tmp/rpgtest/world-history-*')[0]; m=glob.glob('/tmp/rpgtest/meditrader-*')[0]
sys.path[:0]=[str(root/'newtests/Caerness-master'),str(q/'src'),h,m,'/tmp/benchnew/Aevum-main/src','/tmp/benchnew/Maxim-main/src']
from engine import db,ecology,agriculture,merchant,civilian,simulation
from questless import Simulation
from sim.engine import D1Config,D1Sim,V3
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc
from maxim.decisions.causal_link import Valence
from worldsim.config import make_manifest
from worldsim.storage import RunStore
from worldsim.application import simulate
import numpy as np
market={}
for f in [1,.4]:
 r=D1Sim(D1Config(seed=1,years=3,yield_sigma=0,yield_overrides={1:f},kappa=.005,**V3)).run(); market[f]=float(np.mean(r['ask_mean'][365:730]))
results={'market':market,'branches':{}}
for name,f,positive in [('control',1,True),('bad_memory',.4,False),('good_memory',.4,True)]:
 dest=p/(name+'.db'); a=sqlite3.connect(root/'integration_trial/caerness.db');b=sqlite3.connect(dest);a.backup(b);a.close();b.close();os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  field=c.execute('select * from agriculture_fields where id=1').fetchone();day=field['next_harvest_day'];loc=field['location_id'];ecology.configure_environment(c,loc,climate_label='test')
  if f!=1:ecology.add_environmental_condition(c,loc,'crop_loss','test crop loss',day,end_day=day,production_factor=f)
  harvest=agriculture._resolve_field(c,field,day)['actual']; s=Simulation.from_scenario(q/'scenarios/baseline.toml');s.step(14)
  if f!=1:s.shock('site_output',f,25,'crop loss','farms')
  r={'harvest':harvest,'price_index':market[f]/market[1],'delivered':0};results['branches'][name]=r
  if f==1:s.step(35);r['contracts']=len(s.contracts())
  else:
   cid=s.run_until_contract();contract=s.contract(cid);r.update(contract=cid,qty=contract.qty,reward=contract.reward,provenance=s.verify(cid))
   n=NAc()
   for i in range(20): link=n.observe(event_type='tool',event_signature='food expedition',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if positive else Valence.NEGATIVE,delta_seconds=1.)
   v=link.predicted_value; n.save(str(p/(name+'-memory.json')),overwrite=True); n2=NAc();n2.load(str(p/(name+'-memory.json')),apply_decay=False); restored=n2.get_links_for_event('food expedition')[0].predicted_value;assert abs(v-restored)<1e-9
   char={'needs':{'hunger':round(30*r['price_index']),'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]}
   acts=[{'name':'decline','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'accept','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}]
   scores=[score_self_directed_action(char,{'day':1,'hour':10},x) for x in acts];r.update(memory=v,hunger=char['needs']['hunger'],scores=scores,decision=max(scores,key=lambda x:x['score'])['action'])
   if r['decision']=='accept':
    s.accept(cid);s.caravan(str(contract.good),contract.qty);s.step(s.config.contracts.caravan_days);s.deliver(cid)
    stock=c.execute('select * from commercial_stock where id=6').fetchone();seller=stock['enterprise_id'];buyer=civilian.create_enterprise(c,'TEST Guild','merchant_house',location_id=stock['location_id'],cash=300)
    def totals():return [c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(seller,buyer)).fetchone()[0],c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?) and good_id=?',(seller,buyer,stock['good_id'])).fetchone()[0]]
    before=totals();offer=merchant.create_trade_offer(c,seller,stock['id'],contract.qty,contract.reward/contract.qty);trade=merchant.create_trade_contract(c,buyer,offer,contract.qty);merchant.dispatch_trade_contract(c,trade);after=totals();assert all(abs(x-y)<1e-7 for x,y in zip(before,after));r['settlement']={'before':before,'after':after};r['delivered']=contract.qty
    r['updated_memory']=n2.observe(event_type='tool',event_signature='food expedition',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value
   r['quest_status']=str(s.contract(cid).status);s.save(p/(name+'.quest.save'))
  # Annual aggregate scenario proxy, not local causal delivery. No delivery adjustment to avoid unrealistic scale.
  with RunStore.create(p/(name+'-history'),make_manifest(seed=73,provinces=24,overrides={'food_yield':f})) as hs:
   initial=int(hs.load_state().arrays['cohorts'].sum());hr=simulate(hs,1);r['history']={'initial':initial,'final':hr['population'],'validated':hs.validate(deep=True)['ok']}
  r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall());simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'external_history','Regional food scenario',json.dumps(r['history']),location_id=loc))
 print(name,json.dumps(r),flush=True);(p/'results.json').write_text(json.dumps(results,indent=2))
