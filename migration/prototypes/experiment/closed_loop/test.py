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
from questless.player import ActionError
from engine.agriculture import _stock_upsert
import collections
results={}
for name,enabled in [('no_agent',False),('adaptive',True)]:
 dest=p/(name+'.db'); dest.unlink(missing_ok=True); a=sqlite3.connect(root/'integration_trial/caerness.db');b=sqlite3.connect(dest);a.backup(b);a.close();b.close();os.environ['CAERNESS_DB_PATH']=str(dest)
 s=Simulation.from_scenario(q/'scenarios/baseline.toml'); n=NAc(); v=.5
 market=D1Sim(D1Config(seed=1,years=3,yield_sigma=0,yield_overrides={1:.4},kappa=.005,**V3))
 for _ in range(365):market.step()
 initial_cash=s.player()['coin']; pending=None; events=[]; daily=[]; relief=0; delivered=0; attempts=0
 with db.connect() as c:
  loc=c.execute('select location_id from commercial_stock where id=6').fetchone()[0]; good=c.execute('select good_id from commercial_stock where id=6').fetchone()[0]; day=simulation.current_day(c)
  supplier=civilian.create_enterprise(c,'Experiment supplier','merchant_house',location_id=loc,cash=0); agent=civilian.create_enterprise(c,'Experiment adventurer','merchant_house',location_id=loc,owner_actor_id=99,cash=initial_cash); guild=civilian.create_enterprise(c,'Experiment guild','merchant_house',location_id=loc,cash=10000)
  sid=_stock_upsert(c,supplier,loc,good,10000,day)
  def trade(seller,buyer,stock,qty,amount,cid):
   offer=merchant.create_trade_offer(c,seller,stock,qty,amount/qty,metadata={'questless_id':cid}); t=merchant.create_trade_contract(c,buyer,offer,qty);merchant.dispatch_trade_contract(c,t);assert c.execute('select status from merchant_trade_contracts where id=?',(t,)).fetchone()[0]=='fulfilled'
  for tick in range(90):
   if tick in (14,49):s.shock('site_output',.4,25,'crop loss '+str(tick),'farms')
   # External food delivery substitutes for market demand next day, explicit 1:1 experimental units.
   original=market.urban.daily_need; offset=min(relief,original*.5);old_need=market.urban.need_per_capita_year;market.urban.need_per_capita_year=old_need*(1-offset/original);market.step();market.urban.need_per_capita_year=old_need;relief=0
   s.step(); price=market.log['ask_mean'][-1]
   if pending:
    cid,cost,qty,reward=pending; contract=s.contract(cid)
    if str(contract.status)!='accepted':
     events.append({'day':s.day,'id':cid,'outcome':'expired'});v=n.observe(event_type='tool',event_signature='food expedition',outcome_type='result',outcome_signature='result',outcome_valence=Valence.NEGATIVE,delta_seconds=1.).predicted_value;pending=None
    elif s.player()['goods'].get('food',0)>=qty:
     s.deliver(cid); trade(supplier,agent,sid,qty,cost,cid); astock=c.execute('select id from commercial_stock where enterprise_id=? and good_id=?',(agent,good)).fetchone()[0];trade(agent,guild,astock,qty,reward,cid);delivered+=qty;relief=qty
     v=n.observe(event_type='tool',event_signature='food expedition',outcome_type='result',outcome_signature='result',outcome_valence=Valence.POSITIVE if reward>cost else Valence.NEGATIVE,delta_seconds=1.).predicted_value
     events.append({'day':s.day,'id':cid,'outcome':'delivered','qty':qty,'profit':reward-cost,'memory':v});pending=None
   if enabled and pending is None:
    for ct in s.contracts('open'):
     if str(ct.good)!='food':continue
     quote=s.quote(ct.id)
     if not quote or quote.source!='caravan' or quote.cost>s.player()['coin'] or quote.profit<=0:continue
     hunger=min(100,round(45*price/100));char={'needs':{'hunger':hunger,'family_responsibility':50,'safety':50},'traits':{'rule_obedience':0},'activity_preferences':{'train':100*v},'recent_actions':[]}
     acts=[{'name':'decline','action_type':'family_duty','satisfies':{'family_responsibility':40}},{'name':'accept','action_type':'train','satisfies':{'hunger':40},'tags':['risk']}];scores=[score_self_directed_action(char,{'day':s.day,'hour':10},x) for x in acts]
     if max(scores,key=lambda x:x['score'])['action']!='accept':continue
     s.accept(ct.id);before_coin=s.player()['coin'];s.caravan('food',ct.qty);cost=before_coin-s.player()['coin'];pending=(ct.id,cost,ct.qty,ct.reward);attempts+=1;events.append({'day':s.day,'id':ct.id,'outcome':'accepted','cost':cost,'memory':v,'scores':scores});break
   daily.append({'day':s.day,'price':price,'quest_price':s.prices().get('food'),'hungry':s.summary()['hungry_npcs'],'cash':s.player()['coin'],'memory':v,'market_demand_offset':offset,'delivered_total':delivered})
  s.save(p/(name+'.quest.save')); restored=Simulation.load(p/(name+'.quest.save'));assert restored.summary()['state_hash']==s.summary()['state_hash'];n.save(str(p/(name+'.memory.json')),overwrite=True)
  cash=c.execute('select cash from civilian_enterprises where id=?',(agent,)).fetchone()[0];total=c.execute('select sum(cash) from civilian_enterprises where id in (?,?,?)',(supplier,agent,guild)).fetchone()[0]; stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?,?)',(supplier,agent,guild)).fetchone()[0]
  results[name]={'summary':s.summary(),'attempts':attempts,'delivered':delivered,'events':events,'daily':daily,'cash':cash,'initial_cash':initial_cash,'total_cash':total,'total_stock':stock,'integrity':c.execute('pragma integrity_check').fetchone()[0],'foreign_keys':len(c.execute('pragma foreign_key_check').fetchall()),'pending':pending,'audit':s.audit()}
  assert abs(total-(10000+initial_cash))<1e-6 and abs(stock-10000)<1e-6
 (p/'results.json').write_text(json.dumps(results,indent=2));print(name, {k:v for k,v in results[name].items() if k not in ('daily','events','audit')},flush=True)
