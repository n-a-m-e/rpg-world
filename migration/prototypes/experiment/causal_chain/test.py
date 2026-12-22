import sys,glob,json,sqlite3,subprocess,os,dataclasses,time
from pathlib import Path
p=Path(__file__).parent; root=p.parent; croot=root/'newtests/Caerness-master'; groot=root/'newtests/genesis-engine-main/runtime'; qroot=Path(glob.glob('/tmp/rpgtest/questless-*')[0]); sys.path[:0]=[str(croot),str(qroot/'src')]
from engine import db,ecology,agriculture,merchant,civilian
from questless import Simulation
w=json.loads(subprocess.check_output([sys.executable,'-c','from engine.meteorology import _precip_for_chunk,PrecipType; import json; r,t=_precip_for_chunk(.98,29,.95,.95,.92); print(json.dumps(dict(rate=r,type=PrecipType(t).name)))'],cwd=groot))
assert w['type']=='HAIL'; results={'weather':w,'branches':{}}
for factor in [1,.7,.4]:
 dest=p/f'branch-{factor}.db'; a=sqlite3.connect(root/'integration_trial/caerness.db');b=sqlite3.connect(dest);a.backup(b);a.close();b.close();os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  field=c.execute('select * from agriculture_fields where id=1').fetchone(); day=field['next_harvest_day'];loc=field['location_id'];ecology.configure_environment(c,loc,climate_label='test');
  if factor!=1:ecology.add_environmental_condition(c,loc,'hail','Genesis hail',day,end_day=day,production_factor=factor,metadata=w)
  harvest=agriculture._resolve_field(c,field,day)['actual']; base=results['branches'].get('1',{}).get('harvest',harvest); ratio=harvest/base
  s=Simulation.from_scenario(qroot/'scenarios/baseline.toml');s.step(14)
  if factor!=1:s.shock('site_output',ratio,25,'Genesis hail','farms')
  s.step(35); contracts=s.contracts(); r={'harvest':harvest,'ratio':ratio,'contracts':len(contracts)}; results['branches'][str(factor)]=r
  if contracts:
   # replay to first posting so contract is still open
   s=Simulation.from_scenario(qroot/'scenarios/baseline.toml');s.step(14);s.shock('site_output',ratio,25,'Genesis hail','farms');cid=s.run_until_contract();q=s.contract(cid);r.update(contract=cid,reason=q.reason,qty=q.qty,provenance=s.verify(cid),counterfactual=[dataclasses.asdict(x) for x in s.but_for(cid)],day=s.day)
   r['quote']=str(s.quote(cid));r['reward']=q.reward; reward=q.reward; qty=q.qty
   try:
    s.accept(cid);s.caravan(str(q.good),q.qty);s.step(s.config.contracts.caravan_days);s.deliver(cid);r['quest_status']=str(s.contract(cid).status)
   except Exception as e:r['quest_error']=repr(e)
   s.save(p/'quest.save')
   stock=c.execute('select * from commercial_stock where id=6').fetchone();r['available_stock']=stock['quantity']; seller=stock['enterprise_id']; buyer=civilian.create_enterprise(c,'TEST Blacksmiths Guild','merchant_house',location_id=stock['location_id'],cash=300)
   def totals():return [c.execute('select sum(cash) from civilian_enterprises where id in (?,?)',(seller,buyer)).fetchone()[0],c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?) and good_id=?',(seller,buyer,stock['good_id'])).fetchone()[0]]
   before=totals(); offer=merchant.create_trade_offer(c,seller,stock['id'],qty,reward/qty,metadata={'questless_id':cid}); trade=merchant.create_trade_contract(c,buyer,offer,qty);merchant.dispatch_trade_contract(c,trade);after=totals();r['settlement']={'before':before,'after':after,'row':dict(c.execute('select status,amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(trade,)).fetchone())}; assert all(abs(x-y)<1e-7 for x,y in zip(before,after));r['counterfactual_after_delivery']=[dataclasses.asdict(x) for x in s.but_for(cid)];r['integrity']=c.execute('pragma integrity_check').fetchone()[0]
 print(factor,r,flush=True)
(p/'results.json').write_text(json.dumps(results,indent=2))
