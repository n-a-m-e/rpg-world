"""Opt-in native supply replay verification; requires exact historical inputs.

Run via python -m tests.native_supply, separately from routine unit discovery.
"""
from __future__ import annotations
import argparse,collections,json,math,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
from rpg_world.state import backup,connect,data,digest,dump,row,val,gameplay_digest
from rpg_world.economy import SUPPLY_PARENT as PARENT
from rpg_world.information import SupplyScheduler

def run_checks(a):
 s=SupplyScheduler(a.sources);cli=[sys.executable,'-m','rpg_world','--layer','supply'];tests=[];start=time.perf_counter()
 def check(name,ok):
  assert ok,name;tests.append(name);print('PASS',name,flush=True)
 def eq(a,b):return abs(a-b)<1e-7
 def coin(c):return val(c,'select sum(cash) from civilian_enterprises')
 def physical(c):return val(c,'select coalesce(sum(quantity),0) from commercial_stock where good_id in (2,12)')+val(c,"select coalesce(sum(quantity),0) from commercial_shipments where good_id in (2,12) and status in ('in_transit','stalled')")+2*val(c,"select count(*) from work_jobs j join craft_production_orders o on o.id=j.order_id where o.status='in_progress'")
 with connect(a.base) as c:
  original=digest(c);old=dict(c.execute('select id,result from sched_actions'));explore=dict(c.execute('select id,result from explore_runs'));packets=dict(c.execute('select action,packet from story_packets'));fields=[tuple(r) for r in c.execute('select * from agriculture_fields order by id')];harvests=[tuple(r) for r in c.execute('select * from agriculture_harvests order by id')];oldjobs=dict(c.execute('select contract,status from work_jobs'));startcoin=coin(c);startfood=physical(c);tick=s.clock(c)
  beforeqty={i:q for i,q in c.execute('select id,quantity from commercial_stock')};beforecash={i:q for i,q in c.execute('select id,cash from civilian_enterprises')}
  check('Exact prior story checkpoint',original==PARENT)
 with connect(a.db) as c:
  s.verify_full(c);final=digest(c);summary=s.summary_supply(c);actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'renewal:%' order by tick_before,id")]
  check('All 226 prior scheduler receipts unchanged',len(old)==226 and all(val(c,'select result from sched_actions where id=?',(k,))==v for k,v in old.items()))
  check('Prior exploration receipts and 100 story narration packets unchanged',all(val(c,'select result from explore_runs where id=?',(k,))==v for k,v in explore.items()) and len(packets)==100 and all(val(c,'select packet from story_packets where action=?',(k,))==v for k,v in packets.items()))
  check('Previous work fulfilled records retained',all(val(c,'select status from work_jobs where contract=?',(k,))==v for k,v in oldjobs.items()))
  check('260 additional actions advance same clock without calendar jumps',len(actions)==260 and actions[0]['tick_before']==tick and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.clock(c)//48==s.sim.current_day(c))
  check('No agriculture schedules or harvest history changed',fields==[tuple(r) for r in c.execute('select * from agriculture_fields order by id')] and harvests==[tuple(r) for r in c.execute('select * from agriculture_harvests order by id')])
  orders=summary['supplies'];allocated=[r for r in orders if r['status']=='allocated'];q=sum(r['quantity'] for r in allocated);newjobs=[r for r in summary['jobs'] if r['contract'] not in oldjobs];done=[r for r in newjobs if r['status']=='fulfilled'];aid=summary['aid'];meals=[r for r in actions if r['selected']=='meal' and r['outcome']['status']=='completed'];deliv=[r for r in actions if r['selected']=='market:delivery' and r['outcome']['status']=='completed']
  check('At least two real repeated regional deliveries',len(allocated)>=2 and q>=8)
  participants={87,105,106,107,108,109,summary['receiving']}|{val(c,'select enterprise_id from commercial_shipments where id=?',(r['shipment'],)) for r in orders}
  integrated_before=sum(beforecash.get(k,0) for k in participants);integrated_after=sum(s.cash(c,k) for k in participants)
  check('Integrated employer, workers, reserve, escrow and regional suppliers conserve coin',eq(integrated_before,integrated_after))
  # Native background economy runs simultaneously; unrelated aggregate wagering books gain 4.29.
  background=[(i,q-beforecash.get(i,0)) for i,q in c.execute('select id,cash from civilian_enterprises') if i not in participants and not eq(q,beforecash.get(i,0))]
  check('Unrelated native background income is traceable rather than integration-created coin',eq(coin(c)-startcoin,sum(delta for i,delta in background)) and all(eq(delta,val(c,"select coalesce(sum(amount),0) from enterprise_accounts where enterprise_id=? and day>10 and source_kind='betting_market' and account_kind='revenue'",(i,))) for i,delta in background))
  check('Whole-world grain conservation including in-transit and work-in-process, less actual meals',eq(startfood-len(meals),physical(c)))
  check('Raw budget exactly imported paid quantity plus previous calibrated inputs',eq(summary['raw_budget'],8+q) and eq(summary['raw_remaining']+2*len(summary['jobs']),8+q))
  for r in orders:
   ci,sid,off=r['contract'],r['shipment'],r['offer'];ship=row(c,'select * from commercial_shipments where id=?',(sid,));trade=row(c,'select * from merchant_trade_contracts where id=?',(ci,));listing=row(c,'select * from supply_listings where offer=?',(off,));offer=row(c,'select * from merchant_trade_offers where id=?',(off,));
   check(f'Import {ci} uses pre-existing ordinary listing, received before dispatch, at existing exact quote',json.loads(offer['metadata_json'])['source']=='ordinary_public_market_cycle' and listing['arrival_day']<=r['dispatched_tick']//48 and val(c,'select received_day from merchant_offer_awareness where enterprise_id=? and offer_id=?',(summary['receiving'],off))==listing['arrival_day'] and eq(r['cost'],offer['unit_price']*r['quantity']))
   check(f'Import {ci} physical cargo removed from actual source stock',beforeqty[ship['source_stock_id']]>=r['quantity'] and ship['enterprise_id']==offer['seller_enterprise_id'] and ship['recipient_enterprise_id']==summary['receiving'] and ship['destination_location_id']==51 and ship['origin_location_id']!=51)
   if r['status']=='allocated':
    check(f'Import {ci} native journey takes time and settlement precedes allocation',ship['status']=='delivered' and ship['arrived_day']>ship['started_day'] and r['allocated_tick']//48>=ship['arrived_day'] and trade['status']=='fulfilled' and eq(trade['amount_paid'],r['cost']) and eq(val(c,"select sum(amount) from commercial_cash_transfers where trade_contract_id=? and transfer_kind='trade_settlement'",(ci,)),r['cost']))
   check(f'Import {ci} actual reserve funded in full',eq(val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='supply_reserved' and trade_contract_id is null and to_enterprise_id=?",(summary['receiving'],)),sum(x['cost'] for x in orders)))
  for src in {val(c,'select source_stock_id from commercial_shipments where id=?',(r['shipment'],)) for r in orders}:
   dispatched=val(c,"select sum(quantity) from commercial_shipments where source_stock_id=? and status in ('in_transit','stalled','delivered')",(src,))
   check(f'Native source stock {src} conserved and depleted only by dispatched cargo',eq(val(c,'select quantity from commercial_stock where id=?',(src,)),beforeqty[src]-dispatched))
  check('New real contracts, native craft, actual wage settlement resumed for both actors',len(done)>=2 and set(r['actor'] for r in done)=={142,645} and all(val(c,'select status from craft_production_orders where id=?',(r['order_id'],))=='completed' and eq(val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(r['order_id'],)),2) and eq(val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(r['contract'],)),4) for r in done))
  check('All new jobs follow first actual paid shipment arrival',all(val(c,'select tick_before from sched_actions where id=?',(r['start_action'],))>=min(z['allocated_tick'] for z in allocated) for r in newjobs))
  check('At-floor ration transfers use existing employer stock, never instantaneous nutrient recovery',len(aid)>=2 and all(next(x for x in actions if x['id']==r['action'])['outcome']['meal_eaten'] is False and next(x for x in actions if x['id']==r['action'])['needs']['hunger']==100 and val(c,'select count(*) from sched_economy_journal where action=?',(r['action'],))==1 for r in aid))
  check('Both actors consume actual meals following ration',all(any(m['actor']==r['actor'] and m['tick_before']>=val(c,'select tick_before from sched_actions where id=?',(r['action'],)) and m['outcome']['food_consumed']==1 for m in meals) for r in aid))
  check('At least one full paid work -> actual funded local purchase -> actual meal chain',any(any(m['actor']==d['actor'] and m['tick_before']>=d['tick_after'] for m in meals) and row(c,'select 1 from sched_actions where actor=? and tick_before<? and json_extract(result,\'$.selected\') like \'work:deliver:%\'',(d['actor'],d['tick_before'])) and val(c,'select status from merchant_trade_contracts where id=?',(d['outcome']['native_contract'],))=='fulfilled' for d in deliv))
  check('Paid stationary deliveries do not pretend the food has been eaten',len(deliv)>0 and all(d['outcome']['meal_eaten'] is False and d['outcome']['before']['cash']-d['outcome']['after']['cash']==4 and d['outcome']['after']['food']-d['outcome']['before']['food']==2 for d in deliv))
  check('Questless daily classification distinguishes observed poverty from unaffordable non-scarcity',len(summary['need_days'])>0 and sum(r['poverty'] for r in summary['need_days'])>0 and all(r['scarcity']==0 for r in summary['need_days']) and all(json.loads(r['records'])['persistent']==[] for r in summary['need_days']))
  check('New story packets remain observation-specific and preserve prior knowledge',val(c,'select count(*) from story_packets')==360 and val(c,'select count(*) from story_appraisals')>=6)
  check('Read-only view and exact no-op retries',all(s.step(c,i)==json.loads(val(c,'select result from sched_actions where id=?',(i,))) and digest(c)==final for i in ['renewal:0','renewal:97','story:65','work:0']) and s.scene(c,142)['actor']==142 and digest(c)==final)
  check('SQLite integrity and foreign keys',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
 fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True,stderr=subprocess.DEVNULL));check('Fresh process restores exact native and adapter state',fresh['digest']==final)
 for name,module,cmd in [('story.py','rpg_world.story',['run','--count','1','--prefix','old']),('work.py','rpg_world.economy',['run','--count','1','--prefix','old']),('scheduler.py','rpg_world.runtime',['run','--count','1','--prefix','old']),('loop.py','rpg_world.environment',['run','old'])]:
  ret=subprocess.run([sys.executable,'-m',module,'--sources',a.sources,'--db',a.db,*cmd],capture_output=True,text=True)
  with connect(a.db) as c:check('Obsolete '+name+' cannot advance canonical state',ret.returncode==2 and digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_supply(c);h=digest(c);c.execute('begin immediate');s.step(c,'renewal:0');c.commit()
   check('New listing subscriptions have actual native future awareness and no premature cargo',val(c,'select count(*) from supply_listings')>=2 and not row(c,'select 1 from supply_orders') and all(r[0]>s.sim.current_day(c) for r in c.execute('select arrival_day from supply_listings')))
   for k in range(1,100):
    if s.sim.current_day(c)>=12:break
    c.execute('begin immediate');s.step(c,f'renewal:{k}');c.commit()
   check('No order dispatched until awareness is received',s.sim.current_day(c)==12 and not row(c,'select 1 from supply_orders'))
   before=digest(c);stock=physical(c);cash=coin(c);c.execute('begin immediate');dispatch=s.merchant.dispatch_trade_contract
   def fail(*args,**kw):dispatch(*args,**kw);raise RuntimeError('injected after native dispatch')
   try:
    with patch.object(s.merchant,'dispatch_trade_contract',fail):s.step(c,'dispatch-test')
    raise AssertionError('fault did not run')
   except RuntimeError as e:assert str(e)=='injected after native dispatch'
   finally:c.rollback()
   check('Failed dispatch rolls back reserve, native order, source inventory, shipment and clock exactly',digest(c)==before)
   c.execute('begin immediate');r=s.step(c,'dispatch-test');semantic=gameplay_digest(c);c.rollback();check('Explicit rollback restores exact pre-dispatch state',digest(c)==before)
   c.execute('begin immediate');r2=s.step(c,'dispatch-test');c.commit();check('Dispatch replay restores same gameplay state and receipt',r==r2 and gameplay_digest(c)==semantic)
   order=row(c,'select * from supply_orders');sh=row(c,'select * from commercial_shipments where id=?',(order['shipment'],));pending=digest(c)
   check('Actual source removed, cargo in transit, reserve intact and no usable new raw grain',eq(physical(c),stock) and eq(coin(c),cash) and s.raw_available(c)==0 and sh['status']=='in_transit' and eq(s.cash(c,s.supply_cfg(c)['receiving']),order['cost']))
  # Restore the actual dispatched cargo in a new process. Native calendar, not a direct delivery call.
  resume=Path(tmp)/'resume.db';backup(db,resume)
  subprocess.run([*cli,'--sources',a.sources,'--db',str(resume),'run','--count','70','--prefix','resume'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  with connect(resume) as c:check('Cargo resumes in fresh process and becomes raw only after native paid arrival',val(c,'select status from supply_orders where contract=?',(order['contract'],))=='allocated' and val(c,'select amount_paid from merchant_trade_contracts where id=?',(order['contract'],))==order['cost'])
  with connect(db) as c:
   c.execute('begin immediate');s.logistics.cancel_shipment(c,order['shipment'],return_to_source=True);s.collect_supply(c);s.verify_full(c)
   check('Native cancellation at origin returns cargo and reserved cash, not new input',val(c,'select status from supply_orders where contract=?',(order['contract'],))=='cancelled' and val(c,'select status from merchant_trade_contracts where id=?',(order['contract'],))=='cancelled' and eq(val(c,'select quantity from commercial_stock where id=?',(sh['source_stock_id'],)),order['initial_stock']) and s.cash(c,s.supply_cfg(c)['receiving'])==0 and s.raw_available(c)==0 and eq(coin(c),cash));c.rollback()
   check('Cancellation test rolled back exactly',digest(c)==pending)
  # Isolated alternate-route case from same parent, no canonical changes.
  reroute=Path(tmp)/'reroute.db';backup(a.base,reroute)
  with connect(reroute) as c:
   s.install_supply(c);c.execute('begin immediate');s.ecology.add_route_condition(c,12,'closure','Isolated test closure',10,end_day=20,accessibility=0);s.subscribe(c);c.commit()
   check('Public information route changes with real native route closure',not row(c,'select 1 from supply_listings where offer=5') or all(x['route']!=12 for x in json.loads(val(c,'select path from supply_listings where offer=5'))['legs']))
  with connect(a.db) as c:check('Canonical continuation unaffected by all failure branches',digest(c)==final)
 return {'passed':len(tests),'tests':tests,'parent_digest':original,'canonical_digest':final,'elapsed_seconds':round(time.perf_counter()-start,3),'summary':summary,'actions':actions,'meals':len(meals),'paid_local_deliveries':len(deliv),'completed_new_jobs':len(done),'grain_before':startfood,'grain_after':physical(connect(a.db)),'integrated_coin_before':integrated_before,'integrated_coin_after':integrated_after,'background_cash_changes':background,'world_coin_before':startcoin}



def main(argv=None):
    if not __debug__:
        raise RuntimeError("Native regression requires assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', required=True)
    parser.add_argument('--base', required=True, help='Exact historical story parent')
    parser.add_argument('--db', required=True, help='Completed 260-action supply checkpoint')
    parser.add_argument('--results', required=True, help='JSON report path')
    args = parser.parse_args(argv)
    base, db, results = (Path(p).resolve() for p in (args.base, args.db, args.results))
    if not base.is_file() or not db.is_file():
        parser.error('Both input checkpoint files must exist')
    if base.samefile(db):
        parser.error('Parent and continuation must be distinct files')
    if results in (base, db) or (results.exists() and
                                  (results.samefile(base) or results.samefile(db))):
        parser.error('Report must not overwrite either input checkpoint')
    # Even the verifier and historical no-op retries use disposable copies.
    # The caller owns the inputs; native test branches must never mutate them.
    with tempfile.TemporaryDirectory(prefix='rpg-native-supply-') as tmp:
        parent = Path(tmp) / 'parent.db'
        continuation = Path(tmp) / 'continuation.db'
        backup(base, parent)
        backup(db, continuation)
        report = run_checks(argparse.Namespace(
            sources=args.sources, base=str(parent), db=str(continuation)))
    results.write_text(json.dumps(report, indent=2, sort_keys=True))
    print('ALL', report['passed'], 'CHECKS PASSED', flush=True)


if __name__ == '__main__':
    main()
