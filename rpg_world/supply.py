"""Regional food procurement, native shipment reconciliation and scarcity.

The existing scheduler inheritance order is unchanged. Supply observes the
same campaign clock, accounts and native commercial records.
"""
from __future__ import annotations
import collections,json,math
from dataclasses import asdict
from types import SimpleNamespace as N
from .economy import (transfer_cash,create_dispatch_trade,offer_and_dispatch_trade,write_action_economy_journal,
                      local_actor_sellers,local_market_lot,historical_need_world,historical_market_stat,project_ledger_purchase)
from .environment import RegionalNavigation
from .state import data,digest,dump,row,val,sha
from .story import StoryScheduler

SUPPLY_PARENT='5c50df789097110a5c92515973c3219fdf5a7af9f4e541b13fff782e7506ca47'
SUPPLY_SCHEMA='''
create table supply_config(id integer primary key check(id=1), parent text not null, installed_tick integer not null, receiving integer references civilian_enterprises(id), quantity integer not null check(quantity>=2), last_closed_day integer not null);
create table supply_listings(offer integer primary key references merchant_trade_offers(id), seen_tick integer not null, arrival_day integer not null, path text not null);
create table supply_orders(contract integer primary key references merchant_trade_contracts(id), shipment integer unique references commercial_shipments(id), offer integer references merchant_trade_offers(id), dispatched_tick integer not null, quantity integer not null, cost real not null, status text not null check(status in ('in_transit','allocated','quarantined','cancelled','lost')), allocated_tick integer, initial_stock real not null, path text not null);
create table supply_events(id integer primary key,tick integer not null,kind text not null,contract integer references supply_orders(contract),payload text not null);
create table supply_need_days(day integer primary key,records text not null,poverty integer not null,scarcity integer not null,tracker text not null);
create table supply_tracker(id integer primary key check(id=1),payload text not null);
create table supply_aid(action text primary key references sched_actions(id),actor integer references actors(id),contract text references work_contracts(id),day integer not null,source integer references civilian_enterprises(id),recipient integer references civilian_enterprises(id),quantity integer not null check(quantity=1),event integer,unique(actor,day),unique(actor,contract));
'''
class RegionalSupplyOperations:
    def __init__(self,sources):
        super().__init__(sources)
        from engine import ecology,civilian,logistics
        from questless.contracts.needs import NeedTracker,NeedState
        self.ecology=ecology;self.civilian=civilian;self.logistics=logistics;self.NeedTracker=NeedTracker;self.NeedState=NeedState
    def supply_installed(self,c):return row(c,"select 1 from sqlite_master where name='supply_config'") is not None
    def supply_cfg(self,c):return dict(row(c,'select * from supply_config'))
    def supply_event(self,c,kind,ci,payload):c.execute('insert into supply_events(tick,kind,contract,payload) values(?,?,?,?)',(self.clock(c),kind,ci,dump(payload)))
    def install_supply(self,c):
        if self.supply_installed(c):self.verify_full(c);return
        super().verify_full(c);h=digest(c);assert h==SUPPLY_PARENT,'Unexpected parent'
        c.executescript('begin immediate;'+SUPPLY_SCHEMA)
        cfg=self.cfg(c);ent=self.civilian.create_enterprise(c,'Stillwater procurement receiving reserve','other',location_id=cfg['location'],cash=0,capital=0,metadata={'authority':'INTEGRATION_CALIBRATION','purpose':'ring-fenced purchase funds and received cargo; no new coin or stock'})
        t=self.clock(c);c.execute('insert into supply_config values(1,?,?,?,?,?)',(h,t,ent,4,t//48-1))
        c.execute('insert into supply_tracker values(1,?)',(dump({'states':[],'poverty_days':{}}),))
        self.supply_event(c,'installation',None,{'parent':h,'receiving_enterprise':ent,'new_grain':0,'new_coin':0,'preserve_harvest_dates':True})
        self.verify_full(c);c.commit()
    def raw_budget(self,c):
        if not self.supply_installed(c):return super().raw_budget(c)
        return super().raw_budget(c)+val(c,"select coalesce(sum(quantity),0) from supply_orders where status='allocated'")
    def market_filter(self):
        # Reserved supply receiving account is never available to a local meal.
        return super().market_filter()+" and e.id not in (select receiving from supply_config)"
    def world_projection(self,c):
        # No owner on the calibrated receiving account, so it cannot create a fictional rivalry.
        return super().world_projection(c)
    route = RegionalNavigation.route

    def subscribe(self,c):
        # Enterprise-level public listing service; no fictitious merchant character.
        # Awareness becomes usable only after the native route delay; no hidden stock is read here.
        cfg=self.cfg(c);sc=self.supply_cfg(c);day=self.sim.current_day(c);loc=cfg['location'];recv=sc['receiving'];q=sc['quantity']
        if self.raw_available(c)>=2 or row(c,"select 1 from supply_orders where status in ('in_transit','quarantined')"):return
        offers=c.execute("""select o.* from merchant_trade_offers o join civilian_enterprises e on e.id=o.seller_enterprise_id
           where o.status='open' and o.good_id=2 and o.location_id!=? and o.quantity_available>=?
           and e.status in ('active','strained') and (o.expires_day is null or o.expires_day>=?)
           and json_extract(o.metadata_json,'$.source')='ordinary_public_market_cycle'
           and not exists(select 1 from supply_listings s where s.offer=o.id) order by o.id""",(loc,q,day)).fetchall()
        for off in offers:
            # Bounded regional service: only ordinary public notices within four travel days.
            back=self.route(c,off['location_id'],loc,day)
            if not back or back['days']>4:continue
            due=day+back['days']
            if off['expires_day'] is not None and due>off['expires_day']:continue
            self.merchant.observe_trade_offer(c,recv,None,off['id'],received_day=due)
            c.execute('insert into supply_listings values(?,?,?,?)',(off['id'],self.clock(c),due,dump(back)))
    def demand(self,c):
        # Actual local need and inability to buy; poverty is NOT scarcity.
        loc=self.cfg(c)['location'];out=[]
        for a,v in self.accounts(c).items():
            signal=self.market_signal(c,a,account=v)
            if signal['unaffordable'] and v['location']==loc and val(c,'select status from actors where id=?',(a,))=='active':
                out.append({'actor':a,'hunger':signal['hunger'],'cash':v['cash'],'food':v['food']})
        return out
    def move_money(self,c,source,target,amount,kind,contract=None):
        transfer_cash(c,self.sim.current_day(c),source,target,amount,kind,{'authority':'INTEGRATION_CALIBRATION','source':'regional_procurement_reserve'},regional=True,contract=contract)

    def procure(self,c):
        cfg=self.cfg(c);sc=self.supply_cfg(c);day=self.sim.current_day(c);em=cfg['employer'];recv=sc['receiving'];q=sc['quantity']
        if self.raw_available(c)>=2 or self.qty(c,em,2)>=cfg['target'] or self.cash(c,em)<4 or row(c,"select 1 from supply_orders where status in ('in_transit','quarantined')"):return
        needs=self.demand(c)
        if not needs:return
        self.subscribe(c)
        candidates=[]
        for o in c.execute("""select o.*,s.arrival_day from supply_listings s join merchant_trade_offers o on o.id=s.offer
            where s.arrival_day<=? and o.status='open' and o.quantity_available>=?
            and (o.expires_day is null or o.expires_day>=?) order by o.id""",(day,q,day)):
            path=self.route(c,o['location_id'],cfg['location'],day);cost=q*o['unit_price']
            if not path or self.cash(c,em)+1e-8<cost+4:continue
            candidates.append((path['days'],cost,o['id'],dict(o),path))
        for _,cost,_,o,path in sorted(candidates):
            # Source validation at execution boundary, not an omniscient planning observation.
            stock=row(c,'select quantity from commercial_stock where id=? and enterprise_id=?',(o['stock_id'],o['seller_enterprise_id']))
            if stock is None or stock[0]+1e-8<q:continue
            assert abs(self.cash(c,recv))<1e-8 and abs(self.qty(c,recv,2))<1e-8
            c.execute('savepoint regional_dispatch')
            try:
                self.move_money(c,em,recv,cost,'supply_reserved')
                ci,sid=create_dispatch_trade(c,self.merchant,recv,o['id'],q,due_day=day+30,
                    metadata={'authority':'INTEGRATION_CALIBRATION','purpose':'grain for local paid processing','source_offer':o['id'],'quoted_price':o['unit_price']})
                assert sid and val(c,'select status from commercial_shipments where id=?',(sid,))=='in_transit'
                assert abs(val(c,'select quantity from commercial_stock where id=?',(o['stock_id'],))-(stock[0]-q))<1e-8
                c.execute('insert into supply_orders values(?,?,?,?,?,?,\'in_transit\',null,?,?)',(ci,sid,o['id'],self.clock(c),q,cost,stock[0],dump(path)))
                self.supply_event(c,'dispatched',ci,{'offer':o['id'],'source':o['seller_enterprise_id'],'source_stock':o['stock_id'],'source_before':stock[0],'source_after':stock[0]-q,'quantity':q,'cost':cost,'path':path,'demand':needs,'price_source':'actual public offer; native cash on delivery'})
                c.execute('release regional_dispatch');return
            except BaseException:
                c.execute('rollback to regional_dispatch');c.execute('release regional_dispatch');raise
    def collect_supply(self,c):
        return reconcile_supply_shipments(self,c)
    def market_signal(self,c,a,*,account=None):
        ch=data(c,'select payload from explore_minds where actor=?',(a,));v=self.accounts(c)[a] if account is None else account
        need=ch['needs']['hunger']>=15 and v['food']==0 and v['location']==val(c,'select current_location_id from actors where id=?',(a,))
        return {'need':bool(need),'cash':v['cash'],'food':v['food'],'hunger':ch['needs']['hunger'],'unaffordable':bool(need and v['cash']<4)}
    def no_local_seller(self,c,a):
        loc=val(c,'select current_location_id from actors where id=?',(a,));acc=self.accounts(c)
        if next(local_actor_sellers(c,a,loc,acc),None) is not None:return False
        return local_market_lot(c,loc,2,self.market_filter()) is None
    def delivery_offer(self,c,a):
        v=self.market_signal(c,a);me=self.accounts(c)[a];loc=me['location']
        if v['hunger']<100 or not v['need'] or v['unaffordable']:return None
        # A stationary purchase request, not PopSim's blocked exerting purchase recipe.
        # Actual seller dispatches within the same native settlement and is paid the calibrated meal price.
        other=local_market_lot(c,loc,2,self.market_filter())
        if other is None:return None
        return {'seller':other['enterprise'],'stock':other['stock_id'],'quantity':2,'price':2,'total':4,
                'seller_quantity':other['native_food'],'seller_cash':other['native_cash'],'location':loc}
    def food_delivery(self,c,action,a,d):
        offer=self.delivery_offer(c,a);assert offer and offer==d['delivery'];me=self.accounts(c)[a];e=offer['seller'];L=self.Ledger();A=self.Asset
        source=str(e);target=str(me['enterprise']);L.open_account(source,{A.FOOD:math.floor(offer['seller_quantity']),A.COIN:math.floor(offer['seller_cash'])});L.open_account(target,{A.FOOD:me['food'],A.COIN:me['cash']});L.seal()
        project_ledger_purchase(L,A,target,source,2,4,tick=self.clock(c),reason=action);L.check_conservation()
        ci=offer_and_dispatch_trade(c,self.merchant,e,me['enterprise'],offer['stock'],2,2,
            offer_metadata={'integration_action':action,'purpose':'stationary local seller delivery to character at physical floor'},
            contract_metadata={'integration_action':action,'purpose':'stationary local delivery'},observer=a,require_local=True)
        assert self.accounts(c)[a]['food']==L.balance(target,A.FOOD)==2 and self.accounts(c)[a]['cash']==L.balance(target,A.COIN)
        assert math.floor(self.qty(c,e,2))==L.balance(source,A.FOOD) and math.floor(self.cash(c,e))==L.balance(source,A.COIN)
        write_action_economy_journal(c,action,L)
        self.supply_event(c,'local_paid_delivery',None,{'action':action,'actor':a,'trade_contract':ci,'quantity':2,'paid':4,'seller':e,'meal_eaten':False})
        self.advance(c,1);return {'status':'completed','native_contract':ci,'seller':e,'quantity':2,'paid':4,'duration':1,'before':me,'after':self.accounts(c)[a],'meal_eaten':False}
    def aid_offer(self,c,a):
        v=self.market_signal(c,a);cfg=self.cfg(c);day=self.sim.current_day(c)
        if v['hunger']<100 or not v['need'] or not v['unaffordable'] or not self.eligible(c,a) or self.qty(c,cfg['employer'],2)<1:return None
        board=self.board(c)
        job=next((x for x in board.live() if x.status is self.Status.OPEN),None)
        if not job or row(c,'select 1 from supply_aid where actor=? and (day=? or contract=?)',(a,day,job.id)):return None
        return {'contract':job.id,'source':cfg['employer'],'quantity':1,'purpose':'existing emergency work ration at physical floor; no guaranteed acceptance or advance wage'}
    def aid_action(self,c,action,a,d):
        offer=self.aid_offer(c,a);assert offer and offer==d['aid'];cfg=self.cfg(c);me=self.accounts(c)[a];e=cfg['employer'];day=self.sim.current_day(c);L=self.Ledger();A=self.Asset
        source=str(e);target=str(me['enterprise']);L.open_account(source,{A.FOOD:math.floor(self.qty(c,e,2))});L.open_account(target,{A.FOOD:me['food']});L.seal()
        before=self.qty(c,e,2);L.transfer(source,target,A.FOOD,1,tick=self.clock(c),reason='existing emergency work ration');L.check_conservation()
        self.stock(c,e,2,-1);self.stock(c,me['enterprise'],2,1)
        assert math.floor(self.qty(c,e,2))==L.balance(source,A.FOOD) and self.accounts(c)[a]['food']==L.balance(target,A.FOOD)==1
        write_action_economy_journal(c,action,L)
        ev=self.sim.log_event(c,self.sim.SimEvent(day,'work:ration','Existing grain ration received','A local employer released one owned portion to a hungry prospective worker. No work or meal is assumed.',source_actor_id=a,location_id=cfg['location'],visibility='private'))
        c.execute('insert into supply_aid values(?,?,?,?,?,?,1,?)',(action,a,offer['contract'],day,e,me['enterprise'],ev))
        self.supply_event(c,'aid_ration',None,{'action':action,'actor':a,'work_contract':offer['contract'],'quantity':1,'employer_before':before,'employer_after':self.qty(c,e,2),'not_eaten':True})
        self.advance(c,1);return {'status':'completed','event':ev,'quantity':1,'work_contract':offer['contract'],'food_received':1,'duration':1,'meal_eaten':False,'wages_paid':0}
    def decide(self,c,a):
        d=super().decide(c,a);sgn=self.market_signal(c,a);d['market_signal']=sgn
        if sgn['need'] and not sgn['unaffordable'] and d['meal'] is None and self.no_local_seller(c,a) and not row(c,"select 1 from sched_actions where actor=? and tick_before/48=? and json_extract(result,'$.selected')='market:bid' and json_extract(result,'$.outcome.status')='unfilled'",(a,self.clock(c)//48)):
            # A real local market-check action, never an invented historical failed bid.
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['market:bid']=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':'market:bid','action_type':'prepare','satisfies':{'hunger':23}})
            d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        delivery=self.delivery_offer(c,a)
        if delivery:
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['market:delivery']=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':'market:delivery','action_type':'prepare','satisfies':{'hunger':23}})
            d['delivery']=delivery;d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        aid=self.aid_offer(c,a)
        if aid:
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['aid:collect']=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':'aid:collect','action_type':'prepare','satisfies':{'hunger':23}})
            d['aid']=aid;d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        return d
    def market_bid(self,c,action,a,d):
        v=self.market_signal(c,a);assert v['need'] and not v['unaffordable'] and self.no_local_seller(c,a) and self.meal_view(c,a,self.accounts(c)) is None
        ev=self.sim.log_event(c,self.sim.SimEvent(self.clock(c)//48,'market:unfilled','Local food request unfilled','A funded local food request could not be met.',source_actor_id=a,location_id=d['location'],visibility='private'))
        self.advance(c,1);return {'status':'unfilled','quantity':2,'event':ev,'duration':1}
    def tracker(self,c):
        t=self.NeedTracker();j=data(c,'select payload from supply_tracker where id=1');t.poverty_days=collections.Counter({self.Asset(k):v for k,v in j['poverty_days'].items()})
        for r in j['states']:
            d=dict(r);d['good']=self.Asset(d['good']);d['trace']=[tuple(x) for x in d['trace']];s=self.NeedState(**d);t.states[s.subject,s.good]=s
        return t
    def tracker_payload(self,t):return {'states':[asdict(s) for _,s in sorted(t.states.items())],'poverty_days':dict(t.poverty_days)}
    def daily_needs(self,c):
        sc=self.supply_cfg(c);closed=self.sim.current_day(c)-1;t=self.tracker(c);A=self.Asset
        for day in range(sc['last_closed_day']+1,closed+1):
            acts=[(json.loads(d),json.loads(r)) for d,r in c.execute('select decision,result from sched_actions where tick_before>=? and tick_before<? and result is not null order by tick_before',(day*48,(day+1)*48)) if 'market_signal' in json.loads(d)]
            if not acts:
                # No observations: cannot call it a calm market day.
                c.execute('update supply_config set last_closed_day=? where id=1',(day,));continue
            recs=[];npcs={};L=self.Ledger()
            for a,v in self.accounts(c).items():
                ar=[(d,r) for d,r in acts if r['actor']==a];meal=sum(r['outcome']['status']=='completed' and r['selected']=='meal' for d,r in ar)
                poverty=any(d['market_signal']['unaffordable'] for d,r in ar);unfilled=sum(r['selected']=='market:bid' and r['outcome']['status']=='unfilled' for d,r in ar)
                # A day with an actual meal is not classified as a full missed meal day.
                unmet=bool((poverty or unfilled) and not meal);rec={'actor':a,'observations':len(ar),'meal_count':meal,'unmet':int(unmet),'unaffordable':int(poverty and unmet),'unfilled':int(bool(unfilled) and unmet),'actual_failed_bid_count':unfilled}
                recs.append(rec);key=str(a);L.open_account(key,{A.COIN:v['cash'],A.FOOD:v['food']})
                # Reserved output at a processing site is not free transport backlog.
                if ar:npcs[key]=N(id=key,account=key,site_account=key,traits=N(patience=2),history=[N(unmet={A.FOOD:rec['unmet']},unfilled={A.FOOD:rec['unfilled']},unaffordable={A.FOOD:rec['unaffordable']})])
            L.seal();w=N(npcs=npcs,npcs_in_order=lambda:list(npcs.values()),ledger=L,tick=day,config=N(contracts=N(transport_backlog_days=2)),stats=[N(market={A.FOOD:N(unfilled=sum(r['unfilled'] for r in recs))},produced_by_site={})])
            # NeedTracker uses only real observations; no independent economic tick or invented history.
            # A missing NPC day is not a calm day for previously observed needs.
            old={k:v for k,v in t.states.items() if k[0] not in npcs and k[0]!='transport'}
            for k in old:t.states.pop(k)
            t.update(w);persistent=[asdict(x) for x in t.persistent(w)];t.states.update(old)
            payload=self.tracker_payload(t)
            c.execute('update supply_tracker set payload=? where id=1',(dump(payload),))
            c.execute('insert into supply_need_days values(?,?,?,?,?)',(day,dump({'actors':recs,'persistent':persistent,'partial_day':day==sc['installed_tick']//48}),t.poverty_days.get(A.FOOD,0),sum(1 for s in t.states.values() if s.active and s.subject in npcs),dump(payload)))
            c.execute('update supply_config set last_closed_day=? where id=1',(day,))
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        super().advance(c,n,sleep_actor,skip_actor)
        if self.supply_installed(c):self.collect_supply(c)
    def step(self,c,action,actor=None,dc=12):
        if self.action_exists(c,action):return super().step(c,action,actor,dc)
        self.collect_supply(c);self.procure(c);out=super().step(c,action,actor,dc)
        self.daily_needs(c);self.check(c);return out
    def check(self,c):
        super().check(c)
        if not self.supply_installed(c):return
        cfg=self.cfg(c);sc=self.supply_cfg(c);recv=sc['receiving']
        pending=val(c,"select count(*) from supply_orders where status in ('in_transit','quarantined')")
        assert pending<=1
        for r in c.execute('select x.*,t.status trade_status,t.amount_paid,t.buyer_enterprise_id,t.quantity actual_quantity,s.status ship_status,s.quantity cargo_quantity,s.arrived_day from supply_orders x join merchant_trade_contracts t on t.id=x.contract join commercial_shipments s on s.id=x.shipment'):
            assert r['quantity']==r['actual_quantity']==r['cargo_quantity'] and r['buyer_enterprise_id']==recv
            if r['status']=='allocated':assert r['trade_status']=='fulfilled' and r['ship_status']=='delivered' and r['allocated_tick']//48>=r['arrived_day'] and abs(r['amount_paid']-r['cost'])<1e-8
            elif r['status']=='in_transit':assert r['ship_status'] in ('in_transit','stalled') and r['trade_status']=='in_transit' and abs(self.cash(c,recv)-r['cost'])<1e-8 and abs(self.qty(c,recv,2))<1e-8
        if not pending:assert abs(self.cash(c,recv))<1e-8 and abs(self.qty(c,recv,2))<1e-8
        assert not c.execute('select 1 from supply_listings s join merchant_offer_awareness a on a.offer_id=s.offer and a.enterprise_id=? where a.received_day!=s.arrival_day',(recv,)).fetchall()
    def summary_supply(self,c):
        out=self.summary_story(c);sc=self.supply_cfg(c);cfg=self.cfg(c)
        out.update(supply_parent=sc['parent'],receiving=sc['receiving'],employer_cash=self.cash(c,cfg['employer']),employer_food=self.qty(c,cfg['employer'],2),raw_budget=self.raw_budget(c),listings=val(c,'select count(*) from supply_listings'),supplies=[dict(r) for r in c.execute('select x.*,s.status ship_status,s.started_day,s.arrived_day,t.status trade_status,t.amount_paid from supply_orders x join commercial_shipments s on s.id=x.shipment join merchant_trade_contracts t on t.id=x.contract order by x.contract')],need_days=[dict(r) for r in c.execute('select * from supply_need_days order by day')],aid=[dict(r) for r in c.execute('select * from supply_aid order by day,actor')]);return out


def reconcile_supply_shipments(runtime,c):
    """Reconcile native regional shipments against actual payment and cargo state."""
    cfg=runtime.cfg(c);sc=runtime.supply_cfg(c);recv=sc['receiving'];em=cfg['employer'];day=runtime.sim.current_day(c)
    for r in c.execute("""select x.*,s.status ship_status,s.arrived_day,t.status trade_status,t.amount_paid
      from supply_orders x join commercial_shipments s on s.id=x.shipment join merchant_trade_contracts t on t.id=x.contract
      where x.status='in_transit' order by x.contract""").fetchall():
        if r['ship_status']=='delivered' and r['trade_status']=='fulfilled':
            assert r['arrived_day']<=day and abs(r['amount_paid']-r['cost'])<1e-8 and abs(runtime.cash(c,recv))<1e-8
            assert abs(runtime.qty(c,recv,2)-r['quantity'])<1e-8
            # Exactly the paid, physically delivered ordinary grain is reclassified as unsorted.
            before=runtime.raw_available(c);runtime.stock(c,recv,2,-r['quantity']);runtime.stock(c,em,cfg['raw_good'],r['quantity'])
            c.execute("update supply_orders set status='allocated',allocated_tick=? where contract=?",(runtime.clock(c),r['contract']))
            runtime.supply_event(c,'allocated',r['contract'],{'quantity':r['quantity'],'native_arrived_day':r['arrived_day'],'native_paid':r['amount_paid'],'raw_before':before,'raw_after':runtime.raw_available(c),'conserved':True})
        elif r['ship_status'] in ('cancelled','lost'):
            # Native cancellation/loss must not become food. Refund any untouched reserve.
            assert abs(runtime.qty(c,recv,2))<1e-8
            if runtime.cash(c,recv)>0:runtime.move_money(c,recv,em,runtime.cash(c,recv),'supply_reserve_return',r['contract'])
            c.execute("update merchant_trade_contracts set status='cancelled' where id=? and status in ('accepted','in_transit')",(r['contract'],))
            c.execute('update supply_orders set status=? where contract=?',(r['ship_status'],r['contract']))
            runtime.supply_event(c,r['ship_status'],r['contract'],{'not_allocated':True,'cargo_status':r['ship_status']})
        elif r['trade_status']=='breached' or r['ship_status']=='delivered':
            # Native late-delivery breach requires restitution resolution, not invented payment.
            c.execute("update supply_orders set status='quarantined' where contract=?",(r['contract'],))
            runtime.supply_event(c,'quarantined',r['contract'],{'native_trade':r['trade_status'],'native_cargo':r['ship_status'],'not_allocated':True})


class SupplyScheduler(RegionalSupplyOperations, StoryScheduler):
    """Preserve the original cooperative scheduler method order."""



def eligible_caravan_contracts(board, *, good='food'):
    """Read specialist quotes in board order without accepting or advancing them."""
    for contract in board.contracts('open'):
        if str(contract.good)!=good:
            continue
        quote=board.quote(contract.id)
        if not quote or quote.source!='caravan' or quote.cost>board.player()['coin'] or quote.profit<=0:
            continue
        yield contract,quote


def bounded_demand_offset(need, relief, *, fraction=.5):
    """Cap a relief projection; does not change native stocks or consume food."""
    if not all(math.isfinite(x) and x>=0 for x in (need,relief,fraction)) or fraction>1:
        raise ValueError('Invalid relief inputs')
    return min(relief,need*fraction)


def historical_daily_need_projection(board,tracker,ledger,npcs,stats,balances,day,
                                    Asset,Profession,ContractTickReport,check_board):
    """Reconstruct the archived daily household-need projection, not native balances.

    Only the saved specialist need tracker and board are refreshed. The caller
    owns the actual world calendar and must reconcile any resulting contracts.
    """
    for npc in npcs:
        gap=max(0,6-balances[npc.id]['food'])
        npc.history.append(N(unmet={Asset.FOOD:gap},unfilled={Asset.FOOD:0},
            unaffordable={Asset.FOOD:gap if balances[npc.id]['coin']<2 else 0},produced={},idle=0))
    stats.append(historical_market_stat(Asset,2))
    world=historical_need_world(npcs,stats,ledger,tracker,balances,day,2,Asset,Profession)
    tracker.update(world)
    report=ContractTickReport()
    board.generate(world,report)
    check_board(world,board)
    return report
