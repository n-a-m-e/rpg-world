"""Native regional grain procurement -> paid work -> meals, with observed Questless needs.
All state remains in Caerness SQLite. No fabricated harvest, price, offer, cargo or coin.
"""
from __future__ import annotations
import argparse,collections,json,math
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as N
from .upstream import source
from .state import backup,connect,data,digest,dump,row,val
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
class SupplyScheduler(StoryScheduler):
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
    def route(self,c,origin,target,day):
        p=self.ecology.find_route_path(c,origin,target,day=day)
        if not p:return None
        current=origin;clock=day;legs=[]
        for rid in p:
            e=self.ecology.evaluate_route_leg(c,rid,current,day=clock)
            if not e['usable']:return None
            duration=max(1,math.ceil(e['days']));clock+=duration;current=e['target'];legs.append({'route':rid,'to':current,'days':duration})
        assert current==target
        return {'days':clock-day,'legs':legs}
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
            ch=data(c,'select payload from explore_minds where actor=?',(a,))
            if v['cash']<4 and v['food']==0 and ch['needs']['hunger']>=15 and v['location']==loc==val(c,'select current_location_id from actors where id=?',(a,)) and val(c,'select status from actors where id=?',(a,))=='active':out.append({'actor':a,'hunger':ch['needs']['hunger'],'cash':v['cash'],'food':v['food']})
        return out
    def move_money(self,c,source,target,amount,kind,contract=None):
        assert amount>0 and self.cash(c,source)+1e-8>=amount
        for e,delta in ((source,-amount),(target,amount)):c.execute('update civilian_enterprises set cash=cash+?,updated_day=? where id=?',(delta,self.sim.current_day(c),e))
        c.execute('insert into commercial_cash_transfers(day,from_enterprise_id,to_enterprise_id,amount,transfer_kind,trade_contract_id,metadata_json) values(?,?,?,?,?,?,?)',(self.sim.current_day(c),source,target,amount,kind,contract,dump({'authority':'INTEGRATION_CALIBRATION','source':'regional_procurement_reserve'})))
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
                ci=self.merchant.create_trade_contract(c,recv,o['id'],q,due_day=day+30,metadata={'authority':'INTEGRATION_CALIBRATION','purpose':'grain for local paid processing','source_offer':o['id'],'quoted_price':o['unit_price']})
                sid=self.merchant.dispatch_trade_contract(c,ci)
                assert sid and val(c,'select status from commercial_shipments where id=?',(sid,))=='in_transit'
                assert abs(val(c,'select quantity from commercial_stock where id=?',(o['stock_id'],))-(stock[0]-q))<1e-8
                c.execute('insert into supply_orders values(?,?,?,?,?,?,\'in_transit\',null,?,?)',(ci,sid,o['id'],self.clock(c),q,cost,stock[0],dump(path)))
                self.supply_event(c,'dispatched',ci,{'offer':o['id'],'source':o['seller_enterprise_id'],'source_stock':o['stock_id'],'source_before':stock[0],'source_after':stock[0]-q,'quantity':q,'cost':cost,'path':path,'demand':needs,'price_source':'actual public offer; native cash on delivery'})
                c.execute('release regional_dispatch');return
            except BaseException:
                c.execute('rollback to regional_dispatch');c.execute('release regional_dispatch');raise
    def collect_supply(self,c):
        cfg=self.cfg(c);sc=self.supply_cfg(c);recv=sc['receiving'];em=cfg['employer'];day=self.sim.current_day(c)
        for r in c.execute("""select x.*,s.status ship_status,s.arrived_day,t.status trade_status,t.amount_paid
          from supply_orders x join commercial_shipments s on s.id=x.shipment join merchant_trade_contracts t on t.id=x.contract
          where x.status='in_transit' order by x.contract""").fetchall():
            if r['ship_status']=='delivered' and r['trade_status']=='fulfilled':
                assert r['arrived_day']<=day and abs(r['amount_paid']-r['cost'])<1e-8 and abs(self.cash(c,recv))<1e-8
                assert abs(self.qty(c,recv,2)-r['quantity'])<1e-8
                # Exactly the paid, physically delivered ordinary grain is reclassified as unsorted.
                before=self.raw_available(c);self.stock(c,recv,2,-r['quantity']);self.stock(c,em,cfg['raw_good'],r['quantity'])
                c.execute("update supply_orders set status='allocated',allocated_tick=? where contract=?",(self.clock(c),r['contract']))
                self.supply_event(c,'allocated',r['contract'],{'quantity':r['quantity'],'native_arrived_day':r['arrived_day'],'native_paid':r['amount_paid'],'raw_before':before,'raw_after':self.raw_available(c),'conserved':True})
            elif r['ship_status'] in ('cancelled','lost'):
                # Native cancellation/loss must not become food. Refund any untouched reserve.
                assert abs(self.qty(c,recv,2))<1e-8
                if self.cash(c,recv)>0:self.move_money(c,recv,em,self.cash(c,recv),'supply_reserve_return',r['contract'])
                c.execute("update merchant_trade_contracts set status='cancelled' where id=? and status in ('accepted','in_transit')",(r['contract'],))
                c.execute('update supply_orders set status=? where contract=?',(r['ship_status'],r['contract']))
                self.supply_event(c,r['ship_status'],r['contract'],{'not_allocated':True,'cargo_status':r['ship_status']})
            elif r['trade_status']=='breached' or r['ship_status']=='delivered':
                # Native late-delivery breach requires restitution resolution, not invented payment.
                c.execute("update supply_orders set status='quarantined' where contract=?",(r['contract'],))
                self.supply_event(c,'quarantined',r['contract'],{'native_trade':r['trade_status'],'native_cargo':r['ship_status'],'not_allocated':True})
    def market_signal(self,c,a):
        ch=data(c,'select payload from explore_minds where actor=?',(a,));v=self.accounts(c)[a]
        need=ch['needs']['hunger']>=15 and v['food']==0 and v['location']==val(c,'select current_location_id from actors where id=?',(a,))
        return {'need':bool(need),'cash':v['cash'],'food':v['food'],'hunger':ch['needs']['hunger'],'unaffordable':bool(need and v['cash']<4)}
    def no_local_seller(self,c,a):
        loc=val(c,'select current_location_id from actors where id=?',(a,));acc=self.accounts(c)
        if any(x!=a and v['food']>=2 and v['location']==loc==val(c,'select current_location_id from actors where id=?',(x,)) for x,v in acc.items()):return False
        return not row(c,"select 1 from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id where s.location_id=? and e.location_id=? and s.good_id=2 and s.quantity>=2 and e.status in ('active','strained') and e.id not in (select enterprise from sched_accounts) "+self.market_filter(),(loc,loc))
    def delivery_offer(self,c,a):
        v=self.market_signal(c,a);me=self.accounts(c)[a];loc=me['location']
        if v['hunger']<100 or not v['need'] or v['unaffordable']:return None
        # A stationary purchase request, not PopSim's blocked exerting purchase recipe.
        # Actual seller dispatches within the same native settlement and is paid the calibrated meal price.
        other=row(c,"select e.id,s.id,s.quantity,e.cash from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id where s.location_id=? and e.location_id=? and s.good_id=2 and s.quantity>=2 and e.status in ('active','strained') and e.id not in (select enterprise from sched_accounts) "+self.market_filter()+" order by e.id,s.id limit 1",(loc,loc))
        if not other:return None
        return {'seller':other[0],'stock':other[1],'quantity':2,'price':2,'total':4,'seller_quantity':other[2],'seller_cash':other[3],'location':loc}
    def food_delivery(self,c,action,a,d):
        offer=self.delivery_offer(c,a);assert offer and offer==d['delivery'];me=self.accounts(c)[a];e=offer['seller'];L=self.Ledger();A=self.Asset
        source=str(e);target=str(me['enterprise']);L.open_account(source,{A.FOOD:math.floor(offer['seller_quantity']),A.COIN:math.floor(offer['seller_cash'])});L.open_account(target,{A.FOOD:me['food'],A.COIN:me['cash']});L.seal()
        L.transfer(target,source,A.COIN,4,tick=self.clock(c),reason=action);L.transfer(source,target,A.FOOD,2,tick=self.clock(c),reason=action);L.check_conservation()
        o=self.merchant.create_trade_offer(c,e,offer['stock'],2,2,metadata={'integration_action':action,'purpose':'stationary local seller delivery to character at physical floor'})
        self.merchant.observe_trade_offer(c,me['enterprise'],a,o)
        ci=self.merchant.create_trade_contract(c,me['enterprise'],o,2,metadata={'integration_action':action,'purpose':'stationary local delivery'})
        assert self.merchant.dispatch_trade_contract(c,ci) is None and val(c,'select status from merchant_trade_contracts where id=?',(ci,))=='fulfilled'
        assert self.accounts(c)[a]['food']==L.balance(target,A.FOOD)==2 and self.accounts(c)[a]['cash']==L.balance(target,A.COIN)
        assert math.floor(self.qty(c,e,2))==L.balance(source,A.FOOD) and math.floor(self.cash(c,e))==L.balance(source,A.COIN)
        for seq,j in enumerate(L.journal):
            if str(j.kind)!='genesis':c.execute('insert into sched_economy_journal values(?,?,?)',(action,seq,dump(asdict(j))))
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
        for seq,j in enumerate(L.journal):
            if str(j.kind)!='genesis':c.execute('insert into sched_economy_journal values(?,?,?)',(action,seq,dump(asdict(j))))
        ev=self.sim.log_event(c,self.sim.SimEvent(day,'work:ration','Existing grain ration received','A local employer released one owned portion to a hungry prospective worker. No work or meal is assumed.',source_actor_id=a,location_id=cfg['location'],visibility='private'))
        c.execute('insert into supply_aid values(?,?,?,?,?,?,1,?)',(action,a,offer['contract'],day,e,me['enterprise'],ev))
        self.supply_event(c,'aid_ration',None,{'action':action,'actor':a,'work_contract':offer['contract'],'quantity':1,'employer_before':before,'employer_after':self.qty(c,e,2),'not_eaten':True})
        self.advance(c,1);return {'status':'completed','event':ev,'quantity':1,'work_contract':offer['contract'],'food_received':1,'duration':1,'meal_eaten':False,'wages_paid':0}
    def decide(self,c,a):
        d=super().decide(c,a);sgn=self.market_signal(c,a);d['market_signal']=sgn
        if sgn['need'] and not sgn['unaffordable'] and d['meal'] is None and self.no_local_seller(c,a) and not row(c,"select 1 from sched_actions where actor=? and tick_before/48=? and json_extract(result,'$.selected')='market:bid' and json_extract(result,'$.outcome.status')='unfilled'",(a,self.clock(c)//48)):
            # A real local market-check action, never an invented historical failed bid.
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['market:bid']=self.api.score_self_directed_action(ch,{'day':t//48,'hour':t%48//2},{'name':'market:bid','action_type':'prepare','satisfies':{'hunger':23}})['score']
            d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        delivery=self.delivery_offer(c,a)
        if delivery:
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['market:delivery']=self.api.score_self_directed_action(ch,{'day':t//48,'hour':t%48//2},{'name':'market:delivery','action_type':'prepare','satisfies':{'hunger':23}})['score']
            d['delivery']=delivery;d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k))
        aid=self.aid_offer(c,a)
        if aid:
            ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
            d['scores']['aid:collect']=self.api.score_self_directed_action(ch,{'day':t//48,'hour':t%48//2},{'name':'aid:collect','action_type':'prepare','satisfies':{'hunger':23}})['score']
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
        if row(c,'select 1 from sched_actions where id=?',(action,)):return super().step(c,action,actor,dc)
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


import argparse,json,sys,tempfile
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
from .state import backup,connect,data,digest,dump,row,val,sha
from .story import attitude
PARENT='66707913c57835153790b8bdc34e0f6e07d68d0e52a5a7c27dcc64b054c1bd7c'
KIND='completed_paid_work'
SCHEMA='''
create table news_config(id integer primary key check(id=1),parent text not null,installed_tick integer not null);
create table news_origins(contract text primary key references work_contracts(id),claim integer unique references information_claims(id),actor integer references actors(id),action text unique references sched_actions(id),origin_tick integer not null,transfer integer unique references commercial_cash_transfers(id),evidence integer unique references claim_evidence(id));
create table news_contacts(interaction integer primary key references interactions(id),action text unique references sched_actions(id),actor integer references actors(id),target integer references actors(id),invitation_tick integer not null,reply_tick integer,proof integer references interaction_actions(id),learning real);
create table news_access(claim integer references news_origins(claim),holder integer references actors(id),evidence integer unique references claim_evidence(id),source integer references actors(id),parent_evidence integer references news_access(evidence),hop integer not null check(hop>=0),tick integer not null,interaction integer references news_contacts(interaction),primary key(claim,holder));
create table news_deliveries(actor integer references actors(id),claim integer references news_origins(claim),action text references sched_actions(id),primary key(actor,claim));
'''
class NewsScheduler(SupplyScheduler):
    def __init__(self,sources):
        super().__init__(sources)
        sys.path.insert(0,str(source(self.sources,'The-Playing-God-*')/'src'))
        from playing_god.core import information,perception
        self.info=information;self.perception=perception
    def installed_news(self,c):return row(c,"select 1 from sqlite_master where name='news_config'") is not None
    def install_news(self,c):
        if self.installed_news(c):self.verify_full(c);return
        super().verify_full(c);h=digest(c);assert h==PARENT,'Unexpected parent'
        c.executescript('begin immediate;'+SCHEMA)
        c.execute('insert into news_config values(1,?,?)',(h,self.clock(c)))
        self.origins(c);self.verify_full(c);c.commit()
    def origins(self,c):
        day=self.sim.current_day(c);B=self.api.belief
        for j in c.execute("""select j.*,k.payload,o.completed_day,a.id delivery_action,a.result,a.tick_before
          from work_jobs j join work_contracts k on k.id=j.contract
          join craft_production_orders o on o.id=j.order_id
          join sched_actions a on json_extract(a.result,'$.outcome.contract')=j.contract
            and json_extract(a.result,'$.selected')='work:deliver:'||j.contract
            and json_extract(a.result,'$.outcome.status')='completed'
          where j.status='fulfilled' and not exists(select 1 from news_origins n where n.contract=j.contract)
          order by a.tick_before""").fetchall():
            a=j['actor'];k=json.loads(j['payload']);r=json.loads(j['result']);paid=r['outcome']['wages_paid'];when=k['closed_tick'];t=j['tick_before']
            x=row(c,"select * from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(j['contract'],))
            assert k['status']=='fulfilled' and x and x['amount']==paid==k['reward'] and x['day']==when==t//48 and j['completed_day']<=when
            assert x['to_enterprise_id']==self.accounts(c)[a]['enterprise'] and r['actor']==a
            name=val(c,'select name from actors where id=?',(a,));em=val(c,'select name from civilian_enterprises where id=?',(self.cfg(c)['employer'],))
            statement=f"{name} completed a grain-processing contract for {em} and received {paid:g} coins on campaign day {when}."
            cid=B.ensure_claim(c,'work_info:'+j['contract'],statement,subject_kind='actor',subject_id=a,source_kind='firsthand_paid_work',created_day=day)
            eid=B.add_claim_evidence(c,cid,evidence_kind='firsthand_paid_work',summary=statement,source_id=x['id'],source_actor_id=a,reliability=1,salience=.7,domain_key='work',location_id=self.cfg(c)['location'],available_from_day=day,metadata={'contract':j['contract'],'actual_delivery_action':j['delivery_action'],'actual_origin_tick':t,'historical_receipt':True})
            B.observe_claim(c,a,cid,eid,received_day=day,access_kind='own_completed_work',reason='own documented delivery and payment')
            c.execute('insert into news_origins values(?,?,?,?,?,?,?)',(j['contract'],cid,a,j['delivery_action'],t,x['id'],eid))
            c.execute('insert into news_access values(?,?,?,?,null,0,?,null)',(cid,a,eid,a,self.clock(c)))
    def known(self,c,a):
        return c.execute("""select n.*,o.contract,o.actor origin,o.origin_tick,b.confidence,b.updated_day,e.reliability,k.proposition_text
          from news_access n join news_origins o on o.claim=n.claim join claim_evidence e on e.id=n.evidence
          join actor_evidence_access x on x.evidence_id=n.evidence and x.actor_id=n.holder
          join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim
          join information_claims k on k.id=n.claim
          where n.holder=? and b.stance='accepts' and x.received_day<=?
          order by o.origin_tick desc,n.hop,n.claim""",(a,self.clock(c)//48)).fetchall()
    def news_candidates(self,c,a):
        day=self.clock(c)//48
        if not any(0<=day-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS for r in self.known(c,a)):return {}
        if row(c,"select 1 from news_contacts n join interactions i on i.id=n.interaction where n.actor=? and i.status='pending'",(a,)):return {}
        loc=val(c,'select current_location_id from actors where id=?',(a,));out={}
        if not loc or val(c,'select status from actors where id=?',(a,))!='active':return out
        for r in c.execute("""select r.*,b.name from relationships r join actors b on b.id=r.actor_b_id
          where r.actor_a_id=? and b.status='active' and b.actor_type='character' and b.current_location_id=?
          and exists(select 1 from story_contacts s join interactions i on i.id=s.interaction where s.actor=r.actor_a_id and s.target=r.actor_b_id and i.status='accepted')
          order by r.actor_b_id""",(a,loc)):
            b=r['actor_b_id'];n,last=row(c,'select count(*),max(invitation_tick) from news_contacts where actor=? and target=?',(a,b))
            if attitude(r)!='favorable' or r['familiarity']<20 or n>=2 or (last is not None and self.clock(c)-last<144):continue
            out[b]={'target':b,'name':r['name'],'own_stance':r['stance'],'own_trust':r['trust'],'prior_contacts':n}
        return out
    def exchange_bias(self,c,a):
        prior=row(c,'select memory,sha256 from explore_memory where actor=?',(a,))
        if not prior:return 0.0
        assert sha(prior[0])==prior[1];n=self.api.NAc()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'memory.json';p.write_bytes(prior[0]);n.load(str(p),apply_decay=False)
        links=n.get_links_for_event('news:exchange')
        return round(40*(sum(x.predicted_value for x in links)/len(links)-.5),5) if links else 0.0
    def decide(self,c,a):
        d=super().decide(c,a);t=self.clock(c);ch=data(c,'select payload from explore_minds where actor=?',(a,))
        info=[r for r in self.known(c,a) if r['hop']>0 and r['origin']!=a and 0<=t//48-r['origin_tick']//48<=7]
        # Evidence of historic work motivates only already eligible, funded work; not a new offer.
        bias=self.exchange_bias(c,a);d['news_context']={'learned_exchange_bias':bias,'candidates':{},'work_reports':[{'claim':r['claim'],'evidence':r['evidence'],'confidence':r['confidence']} for r in info],'work_bonus':0}
        if info:
            for k in d['scores']:
                if k.startswith('work:start:'):
                    bonus=round(8*max(r['confidence'] for r in info),3);d['scores'][k]+=bonus;d['news_context']['work_bonus']=bonus
        if ch['needs']['social']>=10:
            for b,v in self.news_candidates(c,a).items():
                k=f'news:exchange:{b}';score=self.api.score_self_directed_action(ch,{'day':t//48,'hour':t%48//2},{'name':k,'action_type':'social','satisfies':{'social':30}})['score']
                # Personal willingness, avoid persistent solicitation of the same contact.
                d['scores'][k]=score+(v['own_stance']+v['own_trust'])/20-12*v['prior_contacts']+bias
                d['news_context']['candidates'][k]=v
        d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k));return d
    def news_action(self,c,action,a,d):
        b=int(d['selected'].split(':')[-1]);v=self.news_candidates(c,a).get(b)
        assert v and v==d['news_context']['candidates'][d['selected']]
        t=self.clock(c);day=t//48
        i=self.interactions.create_interaction(c,a,b,'conversation',day,urgency=2,stakes=1,terms={'purpose':'voluntary exchange of shareable local paid-work experiences','news_exchange':True},rationale='Own contact relationship and desire to exchange local news',response_due_day=day+1)
        c.execute('insert into news_contacts(interaction,action,actor,target,invitation_tick) values(?,?,?,?,?)',(i,action,a,b,t))
        self.advance(c,1);return {'status':'invited','interaction':i,'target':b,'due_day':day+1,'duration':1,'physical_meeting':False}
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        if not self.installed_news(c):return super().advance(c,n,sleep_actor,skip_actor)
        original=self.interactions._social_response
        def response(conn,interaction,day):
            q=row(conn,'select * from news_contacts where interaction=?',(interaction['id'],))
            if not q:return original(conn,interaction,day)
            locs=[tuple(row(conn,'select current_location_id,status from actors where id=?',(a,))) for a in (q['actor'],q['target'])]
            if locs[0]!=locs[1] or locs[0][1]!='active' or locs[0][0] is None:
                msg='Local news exchange could not be delivered.'
                conn.execute("update interactions set status='cancelled',resolved_day=?,resolution_summary=? where id=?",(day,msg,q['interaction']))
                return self.interactions.InteractionResult(q['interaction'],'cancelled','undelivered',msg)
            with patch.object(self.interactions,'relationship_view',lambda conn,x,y:self.relationships.relationship_view(conn,y,x)):
                return original(conn,interaction,day)
        with patch.object(self.interactions,'_social_response',response):
            super().advance(c,n,sleep_actor,skip_actor)
        self.collect_news(c)
    def candidate_report(self,c,source,target):
        # Only share if sender's OWN relationship warrants it. Receiver can refuse a stable ID already seen.
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(source,target))
        if attitude(rel)!='favorable' or rel['familiarity']<20:return None
        day=self.clock(c)//48
        for r in self.known(c,source):
            if not 0<=day-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS or r['origin']==target:continue
            if row(c,'select 1 from news_access where claim=? and holder=?',(r['claim'],target)):continue
            return r
        return None
    def transmit(self,c,source,target,report,interaction,proof):
        if report is None:return None
        claim=report['claim']
        if row(c,'select 1 from news_access where claim=? and holder=?',(claim,target)):return None
        # Validate actual sender access and belief; canonical history cannot simply be replayed as fresh testimony.
        assert any(r['claim']==claim and r['evidence']==report['evidence'] for r in self.known(c,source))
        assert 0<=self.clock(c)//48-report['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS
        q=row(c,"select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction where n.interaction=?",(interaction,))
        assert q['status']=='accepted' and {source,target}=={q['actor'],q['target']}
        assert row(c,"select 1 from interaction_actions where id=? and interaction_id=? and action_type='accept' and actor_id=?",(proof,interaction,q['target']))
        rel=row(c,'select * from relationships where actor_a_id=? and actor_b_id=?',(target,source))
        normalized={k:max(0,min(1,rel[k]/100)) for k in ('trust','familiarity')} if rel else None
        reliability=self.info._testimony_reliability(report['confidence'],report['reliability'],normalized)
        if reliability<=0:return None
        B=self.api.belief;day=self.clock(c)//48;hop=report['hop']+1
        meta={'information_id':'work_info:'+report['contract'],'origin_actor':report['origin'],'origin_tick':report['origin_tick'],'parent_evidence':report['evidence'],'hop_count':hop,'source_confidence':report['confidence'],'relationship':normalized,'interaction':interaction}
        eid=B.add_claim_evidence(c,claim,evidence_kind='provenance_testimony',summary=report['proposition_text'],source_id=proof,source_actor_id=source,reliability=reliability,salience=.7,domain_key='work',location_id=val(c,'select current_location_id from actors where id=?',(target,)),available_from_day=day,metadata=meta)
        B.observe_claim(c,target,claim,eid,received_day=day,access_kind='local_testimony',reason='accepted local exchange; original provenance retained')
        c.execute('insert into news_access values(?,?,?,?,?,?,?,?)',(claim,target,eid,source,report['evidence'],hop,self.clock(c),interaction))
        return eid
    def collect_news(self,c):
        for q in c.execute("""select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction where n.reply_tick is null and i.status!='pending' order by i.resolved_day,i.id""").fetchall():
            i,a,b=q['interaction'],q['actor'],q['target'];proof=None;learning=None
            if q['status'] in ('accepted','rejected'):
                proof=val(c,'select id from interaction_actions where interaction_id=? and actor_id=? and action_type=? order by id desc limit 1',(i,b,'accept' if q['status']=='accepted' else 'reject'))
                if q['status']=='accepted':
                    # Plan both disclosures before either can receive new evidence.
                    first,second=self.candidate_report(c,a,b),self.candidate_report(c,b,a)
                    self.transmit(c,a,b,first,i,proof);self.transmit(c,b,a,second,i,proof)
                    self.reward_need(c,a,'social',8,'social');learning=self.learn(c,q['action'],a,'news:exchange')
            c.execute('update news_contacts set reply_tick=?,proof=?,learning=? where interaction=?',(self.clock(c),proof,learning,i))
    def scene(self,c,a):
        s=super().scene(c,a);s['visible_work_reports']=[]
        for r in self.known(c,a):
            if not r['hop']:continue
            source=val(c,'select name from actors where id=?',(r['source'],))
            s['visible_work_reports'].append({'claim':r['claim'],'evidence':r['evidence'],'source':r['source'],'hop':r['hop'],'type':'reported_work','confidence':r['confidence'],'text':f"{source} reported: {r['proposition_text']} This is historical testimony, not a guarantee of available work."})
        return s
    def pending_news_cues(self,c,a,limit):
        out=[v for v in self.scene(c,a)['visible_work_reports'] if not row(c,'select 1 from news_deliveries where actor=? and claim=?',(a,v['claim']))]
        return out[:limit]
    def step(self,c,action,actor=None,dc=12):
        if row(c,'select 1 from sched_actions where id=?',(action,)):return super().step(c,action,actor,dc)
        self.origins(c);out=super().step(c,action,actor,dc);self.origins(c);self.check(c);return out
    def check(self,c):
        super().check(c)
        if not self.installed_news(c):return
        for r in c.execute("""select n.*,o.actor origin,o.evidence root,o.origin_tick,e.reliability,e.source_actor_id,e.claim_id,
          p.hop parent_hop,p.claim parent_claim,p.holder parent_holder,p.tick parent_tick,pe.reliability parent_rel,e.metadata_json
          from news_access n join news_origins o on o.claim=n.claim join claim_evidence e on e.id=n.evidence
          left join news_access p on p.evidence=n.parent_evidence left join claim_evidence pe on pe.id=p.evidence"""):
            assert r['claim']==r['claim_id'] and r['source']==r['source_actor_id'] and r['tick']<=self.clock(c)
            if r['hop']==0:assert r['holder']==r['origin']==r['source'] and r['root']==r['evidence'] and r['interaction'] is None
            else:
                assert r['claim']==r['parent_claim'] and r['hop']==r['parent_hop']+1 and r['parent_holder']==r['source'] and r['parent_tick']<=r['tick'] and r['reliability']<=self.info.TESTIMONY_DECAY*r['parent_rel']+1e-6
                assert r['tick']//48-r['origin_tick']//48<=self.info.MAX_TESTIMONY_AGE_DAYS
                assert row(c,"select 1 from interactions where id=? and status='accepted'",(r['interaction'],))
        assert not c.execute("""select 1 from news_origins n join work_jobs j on j.contract=n.contract
          join commercial_cash_transfers x on x.id=n.transfer where j.status!='fulfilled' or j.actor!=n.actor or x.transfer_kind!='delivery_and_wage'""").fetchall()
        assert not c.execute("""select 1 from news_contacts n join interactions i on i.id=n.interaction
          where n.actor!=i.proposer_actor_id or n.target!=i.recipient_actor_id or (n.reply_tick is null)!=(i.status='pending')""").fetchall()
        assert not c.execute("""select 1 from news_deliveries d left join news_access n on n.holder=d.actor and n.claim=d.claim
          where n.hop is null or n.hop=0""").fetchall()
    def snapshot(self,c,origin):
        p=self.perception;key='work_info:'+origin['contract'];agents=[]
        for r in c.execute("""select n.*,e.reliability,b.stance,b.confidence,b.updated_day,x.received_day
          from news_access n join claim_evidence e on e.id=n.evidence
          left join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim
          left join actor_evidence_access x on x.actor_id=n.holder and x.evidence_id=n.evidence where n.claim=?""",(origin['claim'],)):
            ob=p.Observation(r['tick']//48,KIND,origin['contract'],'completed',str(r['source']),r['reliability'],information_id=key,origin_agent_id=str(origin['actor']),origin_day=origin['origin_tick']//48,hop_count=r['hop'])
            beliefs={}
            if r['stance']=='accepts' and r['received_day'] is not None:beliefs[p.belief_key(KIND,origin['contract'])]=p.Belief(KIND,origin['contract'],'completed',r['confidence'],r['updated_day'],1)
            agents.append(N(id=str(r['holder']),observations=[ob],beliefs=beliefs))
        return asdict(self.info.diffusion_snapshot(agents,key))
    def summary_news(self,c):
        out=self.summary_supply(c);out['news_parent']=val(c,'select parent from news_config')
        out['news_contacts']=[dict(r) for r in c.execute('select n.*,i.status from news_contacts n join interactions i on i.id=n.interaction order by n.interaction')]
        out['diffusion']=[self.snapshot(c,r) for r in c.execute('select * from news_origins order by origin_tick')]
        out['news_access']=[dict(r) for r in c.execute('select n.*,e.reliability,b.confidence,b.stance from news_access n join claim_evidence e on e.id=n.evidence left join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim order by n.tick,n.claim,n.holder')]
        out['news_delivered']=val(c,'select count(*) from news_deliveries');return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('install');i.add_argument('--base',required=True);r=s.add_parser('run');r.add_argument('--count',type=int,default=10);r.add_argument('--prefix',required=True)
    a=s.add_parser('step');a.add_argument('id');a.add_argument('--actor',type=int);v=s.add_parser('view');v.add_argument('--actor',type=int,required=True);s.add_parser('verify');a=p.parse_args();w=NewsScheduler(a.sources)
    if a.cmd=='install':
        backup(a.base,a.db)
        with connect(a.db) as c:w.install_news(c);print(dump(w.summary_news(c)))
    elif a.cmd=='verify':
        with connect(a.db) as c:w.verify_full(c);print(dump(w.summary_news(c)))
    elif a.cmd=='view':
        with connect(a.db) as c:print(dump(w.scene(c,a.actor)))
    elif a.cmd=='step':
        with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,a.id,a.actor)))
    else:
        for i in range(a.count):
            with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,f'{a.prefix}:{i}')),flush=True)
if __name__=='__main__':main()
