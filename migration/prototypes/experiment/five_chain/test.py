import sys,glob,json,sqlite3,subprocess,os,time,shutil
from pathlib import Path
p=Path(__file__).parent; root=p.parent
croot=root/'newtests/Caerness-master'; groot=root/'newtests/genesis-engine-main/runtime'; qroot=Path(glob.glob('/tmp/rpgtest/questless-*')[0]); oroot=Path(glob.glob('/tmp/rpgtest/one-sim-*')[0])/'sim'; hroot=Path(glob.glob('/tmp/rpgtest/world-history-*')[0]);sys.path[:0]=[str(croot),str(qroot/'src'),str(oroot),str(hroot)]
from engine import db,ecology,agriculture,merchant,civilian,simulation
from questless import Simulation
from onesim.sim_model import SimModel
from worldsim.config import make_manifest
from worldsim.storage import RunStore
from worldsim.application import simulate
w=json.loads(subprocess.check_output([sys.executable,'-c','from engine.meteorology import _precip_for_chunk,PrecipType; import json; r,t=_precip_for_chunk(.98,29,.95,.95,.92); print(json.dumps(dict(rate=r,type=PrecipType(t).name)))'],cwd=groot)); assert w['type']=='HAIL'
results={'weather':w,'assumptions':{'hail_crop_factor':.4,'need_delta':.7,'decision_rule':'accept if native dominant need is survival; otherwise decline','regional_food_units':100,'history_scope':'global annual food_yield proxy; new matched worlds, not existing history','buyer_cash':300},'branches':{}}
for name,factor,need in [('control',1,0),('decline',.4,'safety'),('accept',.4,'survival')]:
 t=time.monotonic(); dest=p/(name+'.db'); a=sqlite3.connect(root/'integration_trial/caerness.db');b=sqlite3.connect(dest);a.backup(b);a.close();b.close();os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  field=c.execute('select * from agriculture_fields where id=1').fetchone(); day=field['next_harvest_day'];loc=field['location_id'];ecology.configure_environment(c,loc,climate_label='test')
  if factor!=1:ecology.add_environmental_condition(c,loc,'hail','Genesis hail',day,end_day=day,production_factor=factor,metadata=w)
  harvest=agriculture._resolve_field(c,field,day)['actual']; ratio=harvest/results['branches'].get('control',{}).get('harvest',harvest)
  s=Simulation.from_scenario(qroot/'scenarios/baseline.toml');s.step(14)
  if factor!=1:s.shock('site_output',ratio,25,'Genesis hail','farms')
  r={'harvest':harvest,'ratio':ratio,'delivered':0};results['branches'][name]=r
  if factor==1:s.step(35);r['contracts']=len(s.contracts())
  else:
   cid=s.run_until_contract();q=s.contract(cid);r.update(contract=cid,reason=q.reason,qty=q.qty,reward=q.reward,provenance=s.verify(cid))
   # Identical starting psychological state; experimental need perturbations.
   op=p/(name+'-one.db');shutil.copy2(root/'integration_trial/one.db',op);m=SimModel.load(str(op));m._apply_event_effect({'effect':{'type':'need','need':need,'delta':.7}});m.director.force_custom(q.reason,valence=-.4);row=m.tick_once();dom,urg=m.brain.needs.dominant(m.being.s.needs);accept=dom=='survival';r['psychology']={'need_input':need,'dominant':dom,'urgency':urg,'needs':m.being.s.needs.copy(),'native_action':row['action'],'adapter_accept':accept};m.save();
   if accept:
    s.accept(cid);s.caravan(str(q.good),q.qty);s.step(s.config.contracts.caravan_days);s.deliver(cid);assert str(s.contract(cid).status)=='fulfilled'
    stock=c.execute('select * from commercial_stock where id=6').fetchone();seller=stock['enterprise_id'];buyer=civilian.create_enterprise(c,'TEST Blacksmiths Guild','merchant_house',location_id=stock['location_id'],cash=300)
    def totals():return [c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(seller,buyer)).fetchone()[0],c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?) and good_id=?',(seller,buyer,stock['good_id'])).fetchone()[0]]
    before=totals();offer=merchant.create_trade_offer(c,seller,stock['id'],q.qty,q.reward/q.qty,metadata={'questless_id':cid});trade=merchant.create_trade_contract(c,buyer,offer,q.qty);merchant.dispatch_trade_contract(c,trade);after=totals();assert all(abs(x-y)<1e-7 for x,y in zip(before,after));r['settlement']={'before':before,'after':after,'row':dict(c.execute('select status,amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(trade,)).fetchone())};r['delivered']=r['settlement']['row']['delivered_quantity']
    m.director.force_custom('Food delivery completed; guild paid '+str(q.reward),valence=.6);m.tick_once();m.save()
   r['quest_status']=str(s.contract(cid).status);s.save(p/(name+'.quest.save'));r['psychology']['restored_tick']=SimModel.load(str(op)).tick
  # Native history configuration supports global yield, not external local delivery. Proxy annual yield.
  yield_factor=min(1,ratio+r['delivered']/100);r['history_yield_factor']=yield_factor
  with RunStore.create(p/(name+'-history'),make_manifest(seed=73,provinces=24,overrides={'food_yield':yield_factor})) as hs:
   initial=int(hs.load_state().arrays['cohorts'].sum());hr=simulate(hs,1);ledger=hs.ledger(1);validation=hs.validate(deep=True);r['history']={'initial_population':initial,'final_population':hr['population'],'food_produced':sum(ledger['food_produced']),'food_consumed':sum(ledger['food_consumed']),'population_change':hr['population']-initial,'validation':validation['ok'],'events':validation['events_checked'],'state_hash':hr['state_hash']}
  r['history_event']=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'external_history','Regional food scenario',json.dumps(r['history']),location_id=loc));r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall())
 r['seconds']=time.monotonic()-t;print(name,json.dumps(r),flush=True);(p/'results.json').write_text(json.dumps(results,indent=2))
assert results['branches']['accept']['delivered']>0 and results['branches']['decline']['delivered']==0
