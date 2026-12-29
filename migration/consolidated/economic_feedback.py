"""Historical harvest, contract, regional-history and market feedback profiles.

These are isolated experimental proxy models, not a native unified campaign.
"""
import argparse
from contextlib import closing
import dataclasses
import json
import math
import os
import random
import sqlite3
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace as N

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup
from rpg_world.economy import native_offer_trade,pair_totals
from rpg_world.characters import apply_native_decision
from rpg_world.environment import register_environmental_condition
from rpg_world.supply import eligible_caravan_contracts as eligible_contracts,bounded_demand_offset
from rpg_world.world import transfer_population,import_external_buildings,register_instability_pressure
from migration.consolidated.discovery_profiles import experiment_scores,experiment_outcome,integrity


def weather_probe(runtime):
    code="from engine.meteorology import _precip_for_chunk,PrecipType; import json; r,t=_precip_for_chunk(.98,29,.95,.95,.92); print(json.dumps(dict(rate=r,type=PrecipType(t).name)))"
    report=json.loads(subprocess.check_output([sys.executable,'-c',code],cwd=runtime.resolve()))
    assert report['type']=='HAIL'
    return report


def harvest(c,api,factor,weather=None):
    field=c.execute('select * from agriculture_fields where id=1').fetchone()
    day=field['next_harvest_day'];loc=field['location_id']
    api.ecology.configure_environment(c,loc,climate_label='test')
    if factor!=1:
        if weather is not None:
            register_environmental_condition(c,api.ecology,loc,'hail','Genesis hail',day,end_day=day,production_factor=factor,metadata=weather)
        else:
            register_environmental_condition(c,api.ecology,loc,'crop_loss','test crop loss',day,end_day=day,production_factor=factor)
    return api.agriculture._resolve_field(c,field,day)['actual'],loc


def quest_start(api,scenario,factor,ratio,reason):
    s=api.Simulation.from_scenario(scenario);s.step(14)
    if factor!=1:s.shock('site_output',ratio,25,reason,'farms')
    return s


def quest_deliver(s,cid,q):
    s.accept(cid);s.caravan(str(q.good),q.qty);s.step(s.config.contracts.caravan_days);s.deliver(cid)
    return str(s.contract(cid).status)


def native_dispatch(c,api,seller,buyer,stock,qty,amount,cid,*,include_metadata=True,require_fulfilled=False):
    return native_offer_trade(c,api.merchant,seller,buyer,stock,qty,amount,
        offer_metadata={'questless_id':cid} if include_metadata else None,require_fulfilled=require_fulfilled)


def native_pair_settlement(c,api,cid,qty,reward,stock,buyer_name,*,include_metadata=True,include_row=True):
    seller=stock['enterprise_id']
    buyer=api.civilian.create_enterprise(c,buyer_name,'merchant_house',location_id=stock['location_id'],cash=300)
    before=pair_totals(c,seller,buyer,stock['good_id'])
    trade=native_dispatch(c,api,seller,buyer,stock['id'],qty,reward,cid,include_metadata=include_metadata)
    after=pair_totals(c,seller,buyer,stock['good_id'])
    assert all(abs(x-y)<1e-7 for x,y in zip(before,after))
    r=dict(before=before,after=after)
    if include_row:
        r['row']=dict(c.execute('select status,amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(trade,)).fetchone())
    return r


def history_projection(api,path,factor,*,detailed):
    # Native history supports global annual yield, not local market transfers.
    with api.RunStore.create(path,api.make_manifest(seed=73,provinces=24,overrides={'food_yield':factor})) as hs:
        initial=int(hs.load_state().arrays['cohorts'].sum());hr=api.simulate(hs,1)
        if not detailed:
            return {'initial':initial,'final':hr['population'],'validated':hs.validate(deep=True)['ok']}
        ledger=hs.ledger(1);validation=hs.validate(deep=True)
        return dict(initial_population=initial,final_population=hr['population'],
                    food_produced=sum(ledger['food_produced']),food_consumed=sum(ledger['food_consumed']),
                    population_change=hr['population']-initial,validation=validation['ok'],
                    events=validation['events_checked'],state_hash=hr['state_hash'])


def market_instance(api,factor):
    return api.D1Sim(api.D1Config(seed=1,years=3,yield_sigma=0,yield_overrides={1:factor},kappa=.005,**api.V3))


def market_prices(api):
    import numpy as np
    return {f:float(np.mean(market_instance(api,f).run()['ask_mean'][365:730])) for f in (1,.4)}


def food_scores(api,day,hunger,v):
    return [s for _,s in experiment_scores(api.score_self_directed_action,day,hunger,100*v,
                                           action_name='accept',fallback_name='decline')]


def learn_food(n,api,success):
    return experiment_outcome(n,api.Valence,success,'food expedition')


def causal(c,api,scenario,output,factor,weather,baseline):
    actual,loc=harvest(c,api,factor,weather)
    ratio=actual/(actual if baseline is None else baseline)
    s=quest_start(api,scenario,factor,ratio,'Genesis hail');s.step(35)
    contracts=s.contracts();r={'harvest':actual,'ratio':ratio,'contracts':len(contracts)}
    if contracts:
        # Match the original replay-to-first-posting, including its unconditional shock.
        s=api.Simulation.from_scenario(scenario);s.step(14);s.shock('site_output',ratio,25,'Genesis hail','farms')
        cid=s.run_until_contract();q=s.contract(cid)
        r.update(contract=cid,reason=q.reason,qty=q.qty,provenance=s.verify(cid),
                 counterfactual=[dataclasses.asdict(x) for x in s.but_for(cid)],day=s.day,
                 quote=str(s.quote(cid)),reward=q.reward)
        try:r['quest_status']=quest_deliver(s,cid,q)
        except Exception as exc:r['quest_error']=repr(exc)
        s.save(output/'quest.save')
        # Historical separate settlement calibration deliberately runs even upon a quest error.
        stock=c.execute('select * from commercial_stock where id=6').fetchone();r['available_stock']=stock['quantity']
        r['settlement']=native_pair_settlement(c,api,cid,q.qty,q.reward,stock,'TEST Blacksmiths Guild')
        r['counterfactual_after_delivery']=[dataclasses.asdict(x) for x in s.but_for(cid)]
        integrity(c);r['integrity']='ok'
    else:integrity(c)
    return r


def needs_chain(c,api,scenario,output,name,factor,need,weather,baseline,one_database):
    actual,loc=harvest(c,api,factor,weather);ratio=actual/(actual if baseline is None else baseline)
    s=quest_start(api,scenario,factor,ratio,'Genesis hail')
    r={'harvest':actual,'ratio':ratio,'delivered':0}
    if factor==1:s.step(35);r['contracts']=len(s.contracts())
    else:
        cid=s.run_until_contract();q=s.contract(cid)
        r.update(contract=cid,reason=q.reason,qty=q.qty,reward=q.reward,provenance=s.verify(cid))
        op=output/(name+'-one.db');backup(one_database,op)
        m=api.SimModel.load(str(op))
        m._apply_event_effect({'effect':{'type':'need','need':need,'delta':.7}})
        m.director.force_custom(q.reason,valence=-.4);row=m.tick_once()
        dom,urg=m.brain.needs.dominant(m.being.s.needs);accept=dom=='survival'
        r['psychology']={'need_input':need,'dominant':dom,'urgency':urg,'needs':m.being.s.needs.copy(),'native_action':row['action'],'adapter_accept':accept}
        m.save()
        if accept:
            assert quest_deliver(s,cid,q)=='fulfilled'
            stock=c.execute('select * from commercial_stock where id=6').fetchone()
            r['settlement']=native_pair_settlement(c,api,cid,q.qty,q.reward,stock,'TEST Blacksmiths Guild')
            r['delivered']=r['settlement']['row']['delivered_quantity']
            m.director.force_custom('Food delivery completed; guild paid '+str(q.reward),valence=.6);m.tick_once();m.save()
        r['quest_status']=str(s.contract(cid).status);s.save(output/(name+'.quest.save'))
        r['psychology']['restored_tick']=api.SimModel.load(str(op)).tick
    factor=min(1,ratio+r['delivered']/100);r['history_yield_factor']=factor
    r['history']=history_projection(api,output/(name+'-history'),factor,detailed=True)
    r['history_event']=api.simulation.log_event(c,api.simulation.SimEvent(api.simulation.current_day(c),'external_history','Regional food scenario',json.dumps(r['history']),location_id=loc))
    integrity(c,r)
    return r


def memory_chain(c,api,scenario,output,name,factor,positive,market):
    actual,loc=harvest(c,api,factor)
    s=quest_start(api,scenario,factor,factor,'crop loss')
    r={'harvest':actual,'price_index':market[factor]/market[1],'delivered':0}
    if factor==1:s.step(35);r['contracts']=len(s.contracts())
    else:
        cid=s.run_until_contract();contract=s.contract(cid)
        r.update(contract=cid,qty=contract.qty,reward=contract.reward,provenance=s.verify(cid))
        n=api.NAc()
        for _ in range(20):v=learn_food(n,api,positive)
        file=output/(name+'-memory.json');n.save(str(file),overwrite=True)
        n2=api.NAc();n2.load(str(file),apply_decay=False)
        restored=n2.get_links_for_event('food expedition')[0].predicted_value;assert abs(v-restored)<1e-9
        hunger=round(30*r['price_index']);scores=food_scores(api,1,hunger,v)
        r.update(memory=v,hunger=hunger,scores=scores,decision=max(scores,key=lambda x:x['score'])['action'])
        if r['decision']=='accept':
            quest_deliver(s,cid,contract)
            stock=c.execute('select * from commercial_stock where id=6').fetchone()
            r['settlement']=native_pair_settlement(c,api,cid,contract.qty,contract.reward,stock,'TEST Guild',include_metadata=False,include_row=False)
            # Preserve historical quantity proxy, not confirmed native delivered quantity.
            r['delivered']=contract.qty;r['updated_memory']=learn_food(n2,api,True)
        r['quest_status']=str(s.contract(cid).status);s.save(output/(name+'.quest.save'))
    r['history']=history_projection(api,output/(name+'-history'),factor,detailed=False)
    integrity(c,r)
    api.simulation.log_event(c,api.simulation.SimEvent(api.simulation.current_day(c),'external_history','Regional food scenario',json.dumps(r['history']),location_id=loc))
    integrity(c)
    return r


def accept_caravan(s,ct):
    s.accept(ct.id);before=s.player()['coin'];s.caravan('food',ct.qty)
    return (ct.id,before-s.player()['coin'],ct.qty,ct.reward)


def market_day(market,relief):
    original=market.urban.daily_need;offset=bounded_demand_offset(original,relief)
    old_need=market.urban.need_per_capita_year
    market.urban.need_per_capita_year=old_need*(1-offset/original)
    try:market.step()
    finally:market.urban.need_per_capita_year=old_need
    return offset


def closed_loop(c,api,scenario,output,name,enabled,*,days=90):
    s=api.Simulation.from_scenario(scenario);n=api.NAc();v=.5
    market=market_instance(api,.4)
    for _ in range(365):market.step()
    initial_cash=s.player()['coin'];pending=None;events=[];daily=[];relief=delivered=attempts=0
    loc,good=tuple(c.execute('select location_id,good_id from commercial_stock where id=6').fetchone())
    day=api.simulation.current_day(c)
    supplier=api.civilian.create_enterprise(c,'Experiment supplier','merchant_house',location_id=loc,cash=0)
    agent=api.civilian.create_enterprise(c,'Experiment adventurer','merchant_house',location_id=loc,owner_actor_id=99,cash=initial_cash)
    guild=api.civilian.create_enterprise(c,'Experiment guild','merchant_house',location_id=loc,cash=10000)
    sid=api.agriculture._stock_upsert(c,supplier,loc,good,10000,day)
    for tick in range(days):
        if tick in (14,49):s.shock('site_output',.4,25,'crop loss '+str(tick),'farms')
        offset=market_day(market,relief);relief=0
        s.step();price=market.log['ask_mean'][-1]
        if pending:
            cid,cost,qty,reward=pending;contract=s.contract(cid)
            if str(contract.status)!='accepted':
                events.append({'day':s.day,'id':cid,'outcome':'expired'});v=learn_food(n,api,False);pending=None
            elif s.player()['goods'].get('food',0)>=qty:
                s.deliver(cid)
                native_dispatch(c,api,supplier,agent,sid,qty,cost,cid,require_fulfilled=True)
                astock=c.execute('select id from commercial_stock where enterprise_id=? and good_id=?',(agent,good)).fetchone()[0]
                native_dispatch(c,api,agent,guild,astock,qty,reward,cid,require_fulfilled=True)
                delivered+=qty;relief=qty;v=learn_food(n,api,reward>cost)
                events.append({'day':s.day,'id':cid,'outcome':'delivered','qty':qty,'profit':reward-cost,'memory':v});pending=None
        if enabled and pending is None:
            for ct,_ in eligible_contracts(s):
                hunger=min(100,round(45*price/100));scores=food_scores(api,s.day,hunger,v)
                if max(scores,key=lambda x:x['score'])['action']!='accept':continue
                pending=accept_caravan(s,ct);attempts+=1
                events.append({'day':s.day,'id':ct.id,'outcome':'accepted','cost':pending[1],'memory':v,'scores':scores});break
        daily.append(dict(day=s.day,price=price,quest_price=s.prices().get('food'),hungry=s.summary()['hungry_npcs'],cash=s.player()['coin'],memory=v,market_demand_offset=offset,delivered_total=delivered))
    file=output/(name+'.quest.save');s.save(file);restored=api.Simulation.load(file)
    assert restored.summary()['state_hash']==s.summary()['state_hash']
    n.save(str(output/(name+'.memory.json')),overwrite=True)
    cash=c.execute('select cash from civilian_enterprises where id=?',(agent,)).fetchone()[0]
    total=c.execute('select sum(cash) from civilian_enterprises where id in (?,?,?)',(supplier,agent,guild)).fetchone()[0]
    stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id in (?,?,?)',(supplier,agent,guild)).fetchone()[0]
    r=dict(summary=s.summary(),attempts=attempts,delivered=delivered,events=events,daily=daily,cash=cash,
           initial_cash=initial_cash,total_cash=total,total_stock=stock,pending=pending,audit=s.audit())
    integrity(c,r);assert abs(total-(10000+initial_cash))<1e-6 and abs(stock-10000)<1e-6
    return r


def load_api(profile):
    from engine import db,ecology,agriculture,merchant,civilian
    from questless import Simulation
    if profile!='causal':
        from engine import simulation
    if profile in ('needs','memory'):
        from worldsim.config import make_manifest
        from worldsim.storage import RunStore
        from worldsim.application import simulate
    if profile=='needs':
        from onesim.sim_model import SimModel
    if profile in ('memory','closed-loop'):
        from sim.engine import D1Config,D1Sim,V3
        from aevum.character.decision import score_self_directed_action
        from maxim.decisions.nac import NAc
        from maxim.decisions.causal_link import Valence
    return N(**locals())


def require_rejection(c,action):
    """Expected native rejection must not leak partial writes into the accepted case."""
    c.execute('savepoint rejected_trial')
    try:
        try:action()
        except ValueError:return True
        raise AssertionError('Native operation unexpectedly accepted')
    finally:
        c.execute('rollback to rejected_trial');c.execute('release rejected_trial')


def integration_trade(c,api,quest):
    qty=quest['qty'];assert qty>0
    stock=c.execute('select * from commercial_stock where id=6').fetchone()
    seller=stock['enterprise_id']
    buyer=api.civilian.create_enterprise(c,'TEST external buyer','merchant_house',location_id=stock['location_id'],cash=300)
    rejected=require_rejection(c,lambda:api.merchant.create_trade_offer(c,seller,stock['id'],qty,257/qty))
    qty/=2
    before=pair_totals(c,seller,buyer,stock['good_id'])
    cid=native_dispatch(c,api,seller,buyer,stock['id'],qty,257,quest['id'],require_fulfilled=True)
    after=pair_totals(c,seller,buyer,stock['good_id'])
    row=c.execute('select status,amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(cid,)).fetchone()
    duplicate=require_rejection(c,lambda:api.merchant.dispatch_trade_contract(c,cid))
    assert before==after and row[0]=='fulfilled'
    assert math.isclose(row[1],257) and math.isclose(row[2],qty)
    assert pair_totals(c,seller,buyer,stock['good_id'])==after
    return dict(contract=cid,unscaled_rejected=rejected,quantity=qty,paid=row[1],before=before,after=after,
                duplicate_dispatch_rejected=duplicate)


def integration_history(c,api,event):
    n=event['deltas']['count']
    a,b=[r[0] for r in c.execute('select id from background_population_sources order by population_estimate desc limit 2')]
    return transfer_population(c,api.pop,a,b,n,reason='external test migration',external_id=event['id'])


def integration_weather(c,api,weather):
    field=c.execute('select * from agriculture_fields where id=1').fetchone()
    loc,day=field['location_id'],field['next_harvest_day']
    api.ecology.configure_environment(c,loc,climate_label='test')
    c.execute('savepoint baseline')
    try:base=api.agriculture._resolve_field(c,field,day)
    finally:c.execute('rollback to baseline');c.execute('release baseline')
    register_environmental_condition(c,api.ecology,loc,'hail','Genesis hail',day,end_day=day,production_factor=.7,metadata=weather)
    actual=api.agriculture._resolve_field(c,field,day)
    assert base['actual']>0 and abs(actual['actual']/base['actual']-.7)<1e-8
    return dict(baseline=base['actual'],hail=actual['actual'],
                factor=api.ecology.production_factor(c,loc,day,'food'),
                after_expiry=api.ecology.production_factor(c,loc,day+1,'food'))


def integration_village(c,api,village):
    ids=import_external_buildings(c,api.civilian_life,51,village['world']['seed'],village['buildings'])
    assert ids and len(set(ids))==len(ids)
    return dict(imported=len(ids),location=51,first_id=ids[0],last_id=ids[-1])


def integration_decision(c,api,packet_dir):
    api.mg.set_model_config(c,packet_dir=str(packet_dir))
    rid=api.mg.create_decision_request(c,99,'ACTIVE','chatgpt')['request_id']
    opts=json.loads(c.execute('select input_json from model_requests where id=?',(rid,)).fetchone()[0])['candidate_options']
    if not opts:return dict(candidates=0)
    choice=max(opts,key=lambda x:x['utility_hint'])
    result=apply_native_decision(c,api.mg,rid,choice['candidate_key'],
        'Test selection of highest engine utility; external psychology not yet calibrated.')
    return dict(candidates=len(opts),chosen=choice['candidate_key'],result=result)


def agrarian_projection(c,api,AgrarianSimulation,Institution,branch,tax,rent):
    s=AgrarianSimulation(households=120,seed=7,institution=Institution(
        tax_rate=tax,rent_share=rent,uprising_threshold=1.1))
    s.step(50);m=s.metrics();land=sum(h.land for h in s.households)
    pid,initial=c.execute('select id,stability from political_polities order by id limit 1').fetchone()
    rate=register_instability_pressure(c,api.politics,pid,m['uprising_pressure'],notes='Agrarian scenario pressure projection')
    start=api.simulation.current_day(c);api.simulation.advance_connection(c,90)
    assert api.simulation.current_day(c)==start+90
    final=c.execute('select stability from political_polities where id=?',(pid,)).fetchone()[0]
    result=dict(branch=branch,tax=tax,rent=rent,metrics=m,land=land,rate=rate,initial=initial,final=final)
    integrity(c,result,fk_key='fk')
    return result


def everfeld_market(c,api,branch,samples):
    """Historical price observations, native settlement and authored vault discovery."""
    rng=random.Random(42);belief=api.PriceBelief('test-charcoal',4,8)
    for sample in samples:belief.observe_price(sample,rng)
    price=api.ask_price(belief,'round',rng,allow_typo=False)[0]
    assert math.isfinite(price) and price>0
    ent=c.execute("select id,location_id,cash from civilian_enterprises where name='Test charcoal workshop'").fetchone()
    stock=c.execute("select s.id,s.quantity,s.good_id from commercial_stock s join market_goods g on g.id=s.good_id where s.enterprise_id=? and g.good_key='test-charcoal'",(ent[0],)).fetchone()
    buyer=api.civilian.create_enterprise(c,'Test buyer','merchant_house',location_id=ent[1],cash=100)
    before=pair_totals(c,ent[0],buyer,stock[2])
    contract=native_dispatch(c,api,ent[0],buyer,stock[0],2,2*price,None,include_metadata=False,require_fulfilled=True)
    after=pair_totals(c,ent[0],buyer,stock[2])
    assert all(math.isclose(a,b,abs_tol=1e-7) for a,b in zip(before,after))
    paid,delivered=c.execute('select amount_paid,delivered_quantity from merchant_trade_contracts where id=?',(contract,)).fetchone()
    assert math.isclose(paid,2*price) and math.isclose(delivered,2)
    belief.record_sale(price)
    day=api.simulation.current_day(c)
    d=api.generate_dungeon_instance('test-vault',api.DungeonTheme.EMBER_VAULT,api.DungeonDifficulty.NORMAL,42,day,['99'])
    layout={'rooms':[dataclasses.asdict(x) for x in d.rooms],'traps':len(d.traps),'chests':len(d.chests)}
    loc=c.execute("insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)",
                  ('Test vault','site',ent[1],json.dumps(layout,default=str))).lastrowid
    eid=api.simulation.log_event(c,api.simulation.SimEvent(day,'discovery','Test vault discovered',
        json.dumps({'location':loc}),source_actor_id=99,visibility='private'))
    claim=api.belief.ensure_claim(c,'test-vault','A vault exists nearby',authoritative_event_id=eid)
    evidence=api.belief.add_claim_evidence(c,claim,evidence_kind='observation',summary='Vault observed',reliability=1.)
    api.belief.observe_claim(c,99,claim,evidence)
    assert api.simulation.current_day(c)==day
    result=dict(branch=branch,price=price,midpoint=belief.midpoint(),
        cash=list(c.execute('select cash from civilian_enterprises where id in (?,?) order by id',(ent[0],buyer))),
        status=c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0],
        rooms=len(d.rooms),traps=len(d.traps),chests=len(d.chests),location=loc)
    integrity(c,result,fk_key='fk')
    return result


def run_integration_experiments(a,p):
    from engine import db
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        if a.profile=='integration-round2':
            from engine import merchant,civilian,ecology,agriculture,background_population as pop,model_gateway as mg,civilian_life
            api=N(merchant=merchant,civilian=civilian,ecology=ecology,agriculture=agriculture,pop=pop,mg=mg,civilian_life=civilian_life)
            read=lambda name:json.loads((a.trial_directory/name).read_text())
            cases=[('trade',lambda c:integration_trade(c,api,read('quest.json'))),
                   ('history',lambda c:integration_history(c,api,read('results.json')['history']['payload'])),
                   ('weather',lambda c:integration_weather(c,api,read('weather.json'))),
                   ('village',lambda c:integration_village(c,api,read('village.json'))),
                   ('decision',lambda c:integration_decision(c,api,p/'packets'))]
            out={}
            for name,fn in cases:
                t=time.monotonic()
                f=p/(name+'.db');backup(a.database,f);os.environ['CAERNESS_DB_PATH']=str(f.resolve())
                try:
                    with closing(db.connect()) as c,c:
                        c.row_factory=sqlite3.Row;c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                        r=fn(c);integrity(c,r,fk_key='foreign_key_errors')
                    with closing(db.connect()) as c:integrity(c)
                except Exception as e:r={'error':repr(e)}
                r['seconds']=round(time.monotonic()-t,3);out[name]=r
                print(name,r,flush=True)
                (p/'results.json').write_text(json.dumps(out,indent=2))
            if any('error' in result for result in out.values()):
                raise RuntimeError('One or more native integration branches failed; see results.json')
        elif a.profile=='everfeld-market':
            from engine import simulation,civilian,merchant,belief
            from everfeld.knowledge import PriceBelief,ask_price
            from everfeld.dungeons import generate_dungeon_instance,DungeonTheme,DungeonDifficulty
            api=N(simulation=simulation,civilian=civilian,merchant=merchant,belief=belief,PriceBelief=PriceBelief,
                ask_price=ask_price,generate_dungeon_instance=generate_dungeon_instance,DungeonTheme=DungeonTheme,DungeonDifficulty=DungeonDifficulty)
            out=[]
            for name,samples in [('low',[3]*8),('high',[12]*8)]:
                f=p/(name+'.db');backup(a.database,f);os.environ['CAERNESS_DB_PATH']=str(f.resolve())
                with closing(db.connect()) as c,c:
                    c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                    result=everfeld_market(c,api,name,samples)
                with closing(db.connect()) as c:integrity(c)
                out.append(result)
            (p/'results.json').write_text(json.dumps(out,indent=2,default=list));print(json.dumps(out,indent=2,default=list))
        else:
            from engine import simulation,politics
            from simulation import AgrarianSimulation,Institution
            api=N(simulation=simulation,politics=politics);out=[]
            for name,tax,rent in [('low',.05,.15),('high',.35,.55)]:
                f=p/(name+'.db');backup(a.database,f);os.environ['CAERNESS_DB_PATH']=str(f.resolve())
                with closing(db.connect()) as c,c:
                    c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                    result=agrarian_projection(c,api,AgrarianSimulation,Institution,name,tax,rent)
                with closing(db.connect()) as c:integrity(c)
                out.append(result)
            (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=['causal','needs','memory','closed-loop','integration-round2','agrarian','everfeld-market'],required=True)
    parser.add_argument('--source',type=Path,action='append',required=True,help='Trusted pinned engine import directories')
    parser.add_argument('--database',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--scenario',type=Path,help='Trusted Questless baseline.toml')
    parser.add_argument('--trial-directory',type=Path,help='Historical integration-trial reports for round2')
    parser.add_argument('--weather-runtime',type=Path,help='Trusted Genesis runtime root (isolated subprocess)')
    parser.add_argument('--one-database',type=Path,help='Trusted One Sim starting SQLite database (needs only)')
    a=parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    if a.profile=='integration-round2' and not a.trial_directory:parser.error('--trial-directory required')
    if a.profile not in ('integration-round2','agrarian','everfeld-market') and not a.scenario:parser.error('--scenario required')
    if a.profile in ('causal','needs') and a.weather_runtime is None:parser.error('--weather-runtime required')
    if a.profile=='needs' and a.one_database is None:parser.error('--one-database required for needs')
    p=a.output.resolve();p.mkdir(parents=True,exist_ok=False)
    sys.path[:0]=[str(x.resolve()) for x in a.source]
    if a.profile in ('integration-round2','agrarian','everfeld-market'):return run_integration_experiments(a,p)
    api=load_api(a.profile);scenario=a.scenario.resolve()
    if a.profile in ('causal','needs'):
        weather=weather_probe(a.weather_runtime)
        results=dict(weather=weather,branches={})
        if a.profile=='needs':
            results['assumptions']={'hail_crop_factor':.4,'need_delta':.7,'decision_rule':'accept if native dominant need is survival; otherwise decline','regional_food_units':100,'history_scope':'global annual food_yield proxy; new matched worlds, not existing history','buyer_cash':300}
            cases=[('control',1,0),('decline',.4,'safety'),('accept',.4,'survival')]
        else:cases=[(str(f),f) for f in (1,.7,.4)]
    elif a.profile=='memory':
        market=market_prices(api);results=dict(market=market,branches={});cases=[('control',1,True),('bad_memory',.4,False),('good_memory',.4,True)]
    else:results={};cases=[('no_agent',False),('adaptive',True)]
    previous=os.environ.get('CAERNESS_DB_PATH');baseline=None
    try:
        for case in cases:
            name=case[0];basename='branch-'+name if a.profile=='causal' else name
            t=time.monotonic();dest=p/(basename+'.db');backup(a.database,dest)
            os.environ['CAERNESS_DB_PATH']=str(dest)
            with closing(api.db.connect()) as c,c:
                if a.profile=='causal':r=causal(c,api,scenario,p,case[1],weather,baseline)
                elif a.profile=='needs':r=needs_chain(c,api,scenario,p,*case,weather,baseline,a.one_database)
                elif a.profile=='memory':r=memory_chain(c,api,scenario,p,*case,market)
                else:r=closed_loop(c,api,scenario,p,*case)
            if a.profile in ('causal','needs') and baseline is None:baseline=r['harvest']
            if a.profile=='needs':r['seconds']=time.monotonic()-t
            if a.profile=='closed-loop':
                results[name]=r;print(name,{k:v for k,v in r.items() if k not in ('daily','events','audit')},flush=True)
            else:
                results['branches'][name]=r;print(name,r,flush=True)
            (p/'results.json').write_text(json.dumps(results,indent=2))
        if a.profile=='needs':
            assert results['branches']['accept']['delivered']>0 and results['branches']['decline']['delivered']==0
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous


if __name__=='__main__':
    main()
