"""Paid production and procurement on the exact scheduled campaign checkpoint.

Native craft and accounts remain authoritative. Questless board lifecycle is restored
from SQL on every transition; its posting policy is an explicit local job policy.
"""
from __future__ import annotations
import argparse,collections,json,math,re,tempfile
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace as N
from .runtime import Scheduler, _later_layer_command
from .environment import RegionalNavigation
from .state import backup,connect,digest,dump,row,val,data,sha

from .state import gameplay_digest

SCHEMA="""
create table if not exists work_config(id integer primary key check(id=1),parent text not null,employer integer references civilian_enterprises(id),escrow integer references civilian_enterprises(id),raw_good integer references market_goods(id),recipe integer references craft_recipes(id),location integer references locations(id),target integer not null);
create table if not exists work_sites(actor integer primary key references actors(id),enterprise integer unique references civilian_enterprises(id),site integer unique references production_sites(id));
create table if not exists work_contracts(id text primary key,payload text not null);
create table if not exists work_jobs(contract text primary key references work_contracts(id),actor integer references work_sites(actor),order_id integer unique references craft_production_orders(id),start_action text unique references sched_actions(id),status text not null);
create table if not exists work_events(id integer primary key,tick integer not null,kind text not null,contract text,payload text not null);
create table if not exists work_cooldowns(key text primary key,until_day integer not null);
"""
def transfer_cash(c,day,source,target,amount,kind,metadata,*,regional=False,contract=None):
    """Preserve the two historical ledger policies without duplicating balance updates."""
    cash=val(c,'select cash from civilian_enterprises where id=?',(source,))
    assert amount>0 and cash+(1e-8 if regional else 0)>=amount
    for enterprise,delta in ((source,-amount),(target,amount)):
        if regional:
            c.execute('update civilian_enterprises set cash=cash+?,updated_day=? where id=?',(delta,day,enterprise))
        else:
            c.execute('update civilian_enterprises set cash=cash+? where id=?',(delta,enterprise))
    if regional:
        c.execute('insert into commercial_cash_transfers(day,from_enterprise_id,to_enterprise_id,amount,transfer_kind,trade_contract_id,metadata_json) values(?,?,?,?,?,?,?)',(day,source,target,amount,kind,contract,dump(metadata)))
    else:
        c.execute('insert into commercial_cash_transfers(day,from_enterprise_id,to_enterprise_id,amount,transfer_kind,metadata_json) values(?,?,?,?,?,?)',(day,source,target,amount,kind,dump(metadata)))


class AccountOperations:
    def accounts(self,c):
        out={}
        for a,e,g in c.execute('select actor,enterprise,food_good from sched_accounts order by actor'):
            cash,loc=tuple(row(c,'select cash,location_id from civilian_enterprises where id=?',(e,)))
            food=val(c,'select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=? and location_id=?',(e,g,loc))
            # Disallow fractional native balances rather than rounding or overwriting them.
            if cash!=int(cash) or food!=int(food):raise ValueError('Fractional accounting requires explicit unit conversion')
            out[a]=dict(enterprise=e,good=g,food=int(food),cash=int(cash),location=loc)
        return out
    def meal_view(self,c,actor,accounts):
        me=accounts[actor];loc=val(c,'select current_location_id from actors where id=?',(actor,))
        sellers=[a for a,v in sorted(accounts.items()) if a!=actor and v['location']==loc==val(c,'select current_location_id from actors where id=?',(a,)) and v['food']>=2]
        seller=({'actor':sellers[0],**accounts[sellers[0]]} if sellers else None)
        if seller is None and not me['food']:
            # A locally observed native commercial stock lot, not newly minted food.
            # Whole-unit planning is separate from the untouched fractional residue.
            native=row(c,"select e.id,e.cash,s.quantity,s.id from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id where s.location_id=? and e.location_id=? and s.good_id=? and s.quantity>=2 and e.status in ('active','strained') and e.id not in (select enterprise from sched_accounts) "+self.market_filter()+" order by e.id,s.id limit 1",(loc,loc,me['good']))
            if native:
                seller=dict(actor=None,enterprise=native[0],cash=int(native[1]),food=int(native[2]),native_cash=native[1],native_food=native[2],stock_id=native[3],good=me['good'],location=loc)
        if me['location']!=loc or (not me['food'] and (seller is None or me['cash']<4)):return None
        p=self.planning_person(c,actor)
        tick=self.clock(c)
        vals={'cash':me['cash'],'food':me['food'],'raw':0,'position':'bakery','shop_stock':seller['food'] if seller else 0,'household_food':0,'worker':False}
        knowledge={k:{'value':v,'tick':tick,'source':'current native SQL observation at colocated market','confidence':1} for k,v in vals.items()}
        rec=['purchase','prepare']
        v=self.View(str(actor),tick,p['condition'],knowledge,[self.goal(str(actor),'nourishment','hunger',90,100,priority=10)],p['preferences'],rec,3,p['routine'],{'due':tick+100,'fulfilled':True})
        plan=self.planner.choose(v,horizon=3)
        selected=plan['selected']
        if selected is None or selected['steps'][-1]['recipe']!='prepare':
            return None
        return seller,v,selected

class WorkScheduler(Scheduler):
    def __init__(self,sources):
        super().__init__(sources)
        from engine import craft
        from questless.contracts.engine import ContractBoard,ContractTickReport
        from questless.contracts.model import Contract,ContractKind,Status
        from questless.contracts.provenance import Evidence,Provenance
        from questless.contracts.validation import check_board
        from questless.sim.entities import ESCROW
        self.craft=craft;self.Board=ContractBoard;self.Report=ContractTickReport
        self.Contract=Contract;self.Kind=ContractKind;self.Status=Status
        self.Evidence=Evidence;self.Provenance=Provenance;self.check_board=check_board;self.ESCROW=ESCROW
    def cfg(self,c):return dict(row(c,'select * from work_config'))
    def cash(self,c,e):return val(c,'select cash from civilian_enterprises where id=?',(e,))
    def qty(self,c,e,g):
        return val(c,'select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=?',(e,g))
    def stock(self,c,e,g,n):
        loc=val(c,'select location_id from civilian_enterprises where id=?',(e,))
        return self.agriculture._stock_upsert(c,e,loc,g,n,self.sim.current_day(c))
    def transfer(self,c,src,dst,n,kind,cid):
        transfer_cash(c,self.sim.current_day(c),src,dst,n,kind,{'questless_contract':cid})

    def event(self,c,kind,cid,payload):
        c.execute('insert into work_events(tick,kind,contract,payload) values(?,?,?,?)',(self.clock(c),kind,cid,dump(payload)))
    def install_work(self,c):
        if row(c,"select 1 from sqlite_master where name='work_config'"):
            self.check(c);return
        super().check(c);parent=digest(c)
        assert parent=='4c6c89be6219565dafa60475e12be77246404ee7ab62ebdaaa7f01e61e7a6e25','Not the expected parent checkpoint'
        c.executescript(SCHEMA);c.execute('begin immediate')
        day=self.sim.current_day(c);employer=87;loc=51
        def enterprise(name,actor,kind):
            return c.execute('insert into civilian_enterprises(name,enterprise_kind,owner_actor_id,location_id,cash,capital,metadata_json,created_day,updated_day) values(?,?,?,?,0,0,?,?,?)',(name,kind,actor,loc,dump({'authority':'INTEGRATION_CALIBRATION','purpose':'reserved work or escrow account, no new money or food'}),day,day)).lastrowid
        escrow=enterprise('Stillwater contract escrow',None,'other')
        raw=c.execute("insert into market_goods(good_key,name,category,base_price,unit,notes) values('integration_raw_grain','Unsorted grain','food',2,'portion','Existing grain reclassified for processing; not new harvest')").lastrowid
        before=self.qty(c,employer,2)
        assert before>=8
        self.stock(c,employer,2,-8);self.stock(c,employer,raw,8)
        assert abs(before-self.qty(c,employer,2)-self.qty(c,employer,raw))<1e-8
        recipe=self.craft.create_recipe(c,'integration_sort_grain','Sort and bag grain',2,output_quantity=2,base_duration_days=0.25,metadata={'authority':'INTEGRATION_CALIBRATION'})
        self.craft.add_recipe_input(c,recipe,raw,group_key='unsorted_grain',units_per_batch=2)
        self.craft.add_recipe_facility_requirement(c,recipe,'grain_sorting_station')
        for actor in self.accounts(c):
            ent=enterprise('Reserved grain processing: '+str(actor),actor,'workshop')
            site=c.execute("insert into production_sites(enterprise_id,good_id,capacity_per_30,efficiency,material_access,skilled_labor,production_mode,notes) values(?,2,120,100,100,50,'tracked','Calibrated local grain sorting station')",(ent,)).lastrowid
            self.craft.bind_recipe_to_site(c,site,recipe);self.craft.assign_site_worker(c,site,actor)
            self.craft.add_facility(c,ent,loc,'grain_sorting_station','Grain sorting station')
            c.execute('insert into work_sites values(?,?,?)',(actor,ent,site))
        c.execute('insert into work_config values(1,?,?,?,?,?,?,20)',(parent,employer,escrow,raw,recipe,loc))
        self.event(c,'installation',None,{'parent':parent,'grain_before':before,'finished_after':self.qty(c,employer,2),'raw_after':self.qty(c,employer,raw),'coin_created':0})
        self.check(c);c.commit()
    def market_filter(self):
        return 'and e.id not in (select enterprise from work_sites) and e.id not in (select escrow from work_config)'
    def board(self,c):
        b=self.Board()
        for cid,p in c.execute('select id,payload from work_contracts order by id'):
            d=json.loads(p);q=d.pop('provenance');q['chain']=tuple(self.Evidence(**e) for e in q['chain'])
            d.update(provenance=self.Provenance(**q),kind=self.Kind(d['kind']),status=self.Status(d['status']),good=self.Asset(d['good']),dedup_key=tuple(d['dedup_key']))
            b.contracts[cid]=self.Contract(**d)
        b.next_id=1+max([int(i.split('-')[-1]) for i in b.contracts] or [0])
        b.cooldowns={tuple(json.loads(k)):d for k,d in c.execute('select key,until_day from work_cooldowns')}
        return b
    def save(self,c,b):
        for cid,v in b.contracts.items():c.execute('insert into work_contracts values(?,?) on conflict(id) do update set payload=excluded.payload',(cid,dump(asdict(v))))
        for k,d in b.cooldowns.items():c.execute('insert into work_cooldowns values(?,?) on conflict(key) do update set until_day=excluded.until_day',(dump(k),d))
    def projection(self,c):
        cfg=self.cfg(c);A=self.Asset;L=self.Ledger();em=cfg['employer'];benef=f'enterprise:{em}'
        # Food at the worksite is reserved for delivery; wage account is the actor's personal account.
        mapping={benef:(em,em),self.ESCROW:(cfg['escrow'],cfg['escrow'])}
        for actor,acct in self.accounts(c).items():mapping[str(actor)]=(acct['enterprise'],val(c,'select enterprise from work_sites where actor=?',(actor,)))
        for k,(coin,food) in mapping.items():L.open_account(k,{A.COIN:math.floor(self.cash(c,coin)),A.FOOD:math.floor(self.qty(c,food,2))})
        L.seal()
        # Native contract-history analytics require daily Questless market histories: not synthesized.
        # Only lifecycle functions that need no independent world simulation are used here.
        world=N(ledger=L,tick=self.sim.current_day(c),config=N(contracts=N(max_open=1,cooldown_days=1)),
                npcs={benef:N(history=[],guild_id=None)},guilds={},stats=[])
        return world,mapping
    def sync_ledger(self,c,world,mapping,cid,kind):
        L=world.ledger;A=self.Asset
        L.check_conservation()
        entries=[]
        for j in L.journal:
            if str(j.kind)=='genesis':continue
            assert str(j.kind)=='transfer'
            if j.asset==A.COIN:self.transfer(c,mapping[j.src][0],mapping[j.dst][0],j.qty,kind,cid)
            elif j.asset==A.FOOD:
                self.stock(c,mapping[j.src][1],2,-j.qty);self.stock(c,mapping[j.dst][1],2,j.qty)
            else:raise AssertionError(j.asset)
            entries.append(asdict(j))
        for k,(coin,food) in mapping.items():
            assert math.floor(self.cash(c,coin))==L.balance(k,A.COIN)
            assert math.floor(self.qty(c,food,2))==L.balance(k,A.FOOD)
        self.event(c,kind,cid,{'ledger':entries,'balances':L.snapshot()})
    def raw_available(self,c):
        cfg=self.cfg(c)
        return self.qty(c,cfg['employer'],cfg['raw_good'])
    def raw_budget(self,c):return 8
    def eligible(self,c,a):
        cfg=self.cfg(c);me=self.accounts(c)[a]
        return (me['cash']<4 and me['food']==0 and me['location']==cfg['location']==val(c,'select current_location_id from actors where id=?',(a,)) and self.raw_available(c)>=2
            and not row(c,"select 1 from work_jobs where actor=? and status in ('processing','expired_pending')",(a,))
            and val(c,'select status from actors where id=?',(a,))=='active')
    def refresh(self,c,post=True):
        cfg=self.cfg(c);board=self.board(c);day=self.sim.current_day(c);em=cfg['employer'];benef=f'enterprise:{em}'
        reconcile_work_lifecycle(self,c,board,day,em)
        if not post:return
        key=(benef,str(self.Kind.PROCUREMENT),str(self.Asset.FOOD))
        # Standing procurement policy: at most two units per job, paid solely from actual funds.
        # This is not upstream scarcity-based ContractBoard.generate.
        if board.live() or board.cooldowns.get(key,-1)>day or self.cash(c,em)<4 or self.raw_available(c)<2 or self.qty(c,em,2)>=cfg['target']:return
        if not any(self.eligible(c,a) for a in self.accounts(c)):return
        w,m=self.projection(c);cid=f'C-{board.next_id:04d}'
        w.ledger.transfer(benef,self.ESCROW,self.Asset.COIN,4,tick=day,reason=f'processing contract {cid}')
        evidence=(self.Evidence(day,'stock_target',benef,'finished_grain',self.qty(c,em,2),cfg['target']),
                  self.Evidence(day,'available_input',benef,'unsorted_grain',self.raw_available(c),2),
                  self.Evidence(day,'funding_decision',benef,'escrowed_coin',4,baseline=self.cash(c,em),caused_by=(0,1)))
        contract=self.Contract(id=cid,kind=self.Kind.PROCUREMENT,requester=benef,funder=benef,good=self.Asset.FOOD,qty=2,beneficiaries={benef:2},reward=4,rep_reward=0,created_tick=day,deadline_tick=day+5,dedup_key=key,provenance=self.Provenance(evidence,gameplay_digest(c),notes=('Local standing procurement policy; not Questless scarcity generation.',)),reason='Sort and return two portions of employer-provided grain.')
        board.contracts[cid]=contract;self.sync_ledger(c,w,m,cid,'escrow_funded');self.save(c,board)
    def work_plan(self,c,a):
        cfg=self.cfg(c);me=self.accounts(c)[a]
        person=self.planning_person(c,a)
        t=self.clock(c)
        vals={'cash':me['cash'],'food':me['food'],'raw':2,'position':'bakery','shop_stock':int(self.qty(c,cfg['employer'],2)),'household_food':0,'worker':True}
        knowledge={k:{'value':v,'tick':t,'source':'observed local escrow-funded job; input allocated on acceptance','confidence':1} for k,v in vals.items()}
        view=self.View(str(a),t,person['condition'],knowledge,[self.goal(str(a),'cash','paid shift',me['cash']+4,me['cash']+4,priority=10)],person['preferences'],['shift'],3,person['routine'],{'due':t+100,'fulfilled':False})
        plan=self.planner.choose(view,horizon=3)['selected']
        if plan is None or plan['steps']!=[{'recipe':'shift','terms':{}}]:return None
        forecast,error=self.expand(view,self.initial(view),plan['steps'][0],3)
        assert not error and forecast['cash']==me['cash']+4 and forecast['raw']==0 and forecast['shop_stock']==vals['shop_stock']+2
        return {'plan':plan,'projected':{'cash':forecast['cash'],'raw':0,'shop_stock':forecast['shop_stock']},'conditional_duration':'native craft order finishes on its scheduled day, not PopSim one-tick proxy'}
    def decide(self,c,a):
        d=super().decide(c,a);board=self.board(c);cfg=self.cfg(c)
        job=row(c,"select j.contract,o.status from work_jobs j join craft_production_orders o on o.id=j.order_id where j.actor=? and j.status='processing'",(a,))
        if job and job[1]=='completed' and d['location']==cfg['location']:
            name='work:deliver:'+job[0];d['selected']=name;d['scores'][name]=10000
            d['work']={'reason':'Complete accepted funded obligation before other activities'}
        elif self.eligible(c,a):
            open_contract=next((v for v in board.live() if v.status is self.Status.OPEN),None)
            if open_contract:
                plan=self.work_plan(c,a)
                if plan:
                    ch=data(c,'select payload from explore_minds where actor=?',(a,));t=self.clock(c)
                    mem=row(c,'select memory,sha256 from explore_memory where actor=?',(a,))
                    if mem:
                        with tempfile.TemporaryDirectory() as tmp:
                            n=self.load_memory(mem,Path(tmp)/'memory.json')
                        links=n.get_links_for_event('work:paid_shift')
                        if links:
                            ch.setdefault('activity_preferences',{})['work']=100*links[0].predicted_value
                            plan['learned_work_preference']=ch['activity_preferences']['work']
                    # Anticipated ability to afford food, not immediate nutritional recovery.
                    name='work:start:'+open_contract.id
                    d['scores'][name]=self.score_action(ch,{'day':t//48,'hour':t%48//2},{'name':name,'action_type':'work','satisfies':{'hunger':23}})
                    d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k));d['work']=plan
        return d
    def job_action(self,c,action,a,d):
        _,verb,cid=d['selected'].split(':');board=self.board(c);contract=board.contracts[cid];cfg=self.cfg(c);em=cfg['employer'];raw=cfg['raw_good']
        ent,site=tuple(row(c,'select enterprise,site from work_sites where actor=?',(a,)));day=self.sim.current_day(c)
        assert d['location']==cfg['location']==val(c,'select current_location_id from actors where id=?',(a,))
        if verb=='start':
            return start_work_job(self,c,action,a,d,board,contract,cid,em,ent,site,raw,day)
        return fulfil_work_job(self,c,action,a,board,contract,cid,em,ent,day)
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        old=self.sim.current_day(c)
        super().advance(c,n,sleep_actor,skip_actor)
        if self.sim.current_day(c)!=old and row(c,"select 1 from sqlite_master where name='work_config'"):
            self.refresh(c,post=False)
    def step(self,c,action,actor=None,dc=12):
        if not self.action_exists(c,action):self.refresh(c)
        return super().step(c,action,actor,dc)
    def check(self,c):
        super().check(c)
        if not row(c,"select 1 from sqlite_master where name='work_config'"):return
        cfg=self.cfg(c);board=self.board(c);world,mapping=self.projection(c);self.check_board(world,board)
        assert self.cash(c,cfg['escrow'])==sum(v.reward for v in board.live())
        for j in c.execute('select * from work_jobs'):
            contract=board.contracts[j['contract']]
            order=row(c,'select status,production_site_id from craft_production_orders where id=?',(j['order_id'],))
            assert order[1]==val(c,'select site from work_sites where actor=?',(j['actor'],))
            assert contract.accepted_by==str(j['actor'])
            assert contract.status is ({'processing':self.Status.ACCEPTED,'fulfilled':self.Status.FULFILLED,'expired_pending':self.Status.EXPIRED,'reclaimed':self.Status.EXPIRED}[j['status']])
            assert val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(j['order_id'],))==2
            if j['status'] in ('fulfilled','reclaimed'):
                assert order[0]=='completed'
                assert val(c,'select sum(quantity) from craft_output_lots where order_id=?',(j['order_id'],))==2
        for v in board.contracts.values():
            assert (row(c,'select 1 from work_jobs where contract=?',(v.id,)) is not None)==(v.accepted_by is not None)
        assert self.raw_available(c)>=0
        assert abs(self.raw_available(c)+2*val(c,'select count(*) from work_jobs')-self.raw_budget(c))<1e-8
        for actor,ent in c.execute('select actor,enterprise from work_sites'):
            assert self.qty(c,ent,cfg['raw_good'])==0 and self.cash(c,ent)==0
            reserved=val(c,"select count(*) from work_jobs j join craft_production_orders o on o.id=j.order_id where j.actor=? and j.status in ('processing','expired_pending') and o.status='completed'",(actor,))
            assert self.qty(c,ent,2)==2*reserved
        assert all(v.deadline_tick>self.sim.current_day(c) for v in board.live())
    def summary(self,c):
        return {'digest':digest(c),'tick':self.clock(c),'day':self.sim.current_day(c),'accounts':self.accounts(c),'parent':self.cfg(c)['parent'],'raw_remaining':self.raw_available(c),'escrow':self.cash(c,self.cfg(c)['escrow']),'contracts':[asdict(x) for x in self.board(c).contracts.values()],'jobs':[dict(j) for j in c.execute('select * from work_jobs')]}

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
            ch=data(c,'select payload from explore_minds where actor=?',(a,))
            if v['cash']<4 and v['food']==0 and ch['needs']['hunger']>=15 and v['location']==loc==val(c,'select current_location_id from actors where id=?',(a,)) and val(c,'select status from actors where id=?',(a,))=='active':out.append({'actor':a,'hunger':ch['needs']['hunger'],'cash':v['cash'],'food':v['food']})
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
        return reconcile_supply_shipments(self,c)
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

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('install');i.add_argument('--base',required=True)
    r=s.add_parser('run');r.add_argument('--count',type=int,default=10);r.add_argument('--prefix',required=True)
    a=s.add_parser('step');a.add_argument('id');a.add_argument('--actor',type=int)
    s.add_parser('verify');a=p.parse_args(argv)
    if a.cmd!='install' and Path(a.db).is_file():
        with connect(a.db) as c:
            command=_later_layer_command(c)
            if command and command!='python -m rpg_world.economy':
                p.error(f'Use {command} for this campaign; work CLI is disabled.')
    w=WorkScheduler(a.sources)
    if a.cmd=='install':
        backup(a.base,a.db)
        with connect(a.db) as c:w.install_work(c);print(dump(w.summary(c)))
    elif a.cmd=='verify':
        with connect(a.db) as c:w.check(c);print(dump(w.summary(c)))
    elif a.cmd=='step':
        with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,a.id,a.actor)))
    else:
        for i in range(a.count):
            with connect(a.db) as c:c.execute('begin immediate');print(dump(w.step(c,f'{a.prefix}:{i}')),flush=True)


def advance_material_aging(c,worker,world_time,spawn=(),practices=()):
    """Persist Genesis material state and project quality onto native assets atomically.

    Caller supplies an existing transaction and authoritative world time.
    Spawn entries use the native strategic asset ID as their stable ID.
    """
    if not c.in_transaction:raise ValueError('Material aging requires an active transaction')
    c.execute('create table if not exists material_aging_state(id integer primary key check(id=1),payload text not null,sha256 text not null,world_time integer not null)')
    c.execute('create table if not exists material_aging_assets(asset integer primary key references strategic_assets(id),instance text not null)')
    prior=row(c,'select payload,sha256,world_time from material_aging_state where id=1')
    if prior:
        assert sha(prior[0])==prior[1]
        if world_time<prior[2]:raise ValueError('Material aging cannot reverse time')
    mapping=dict(c.execute('select asset,instance from material_aging_assets'))
    for item in spawn:
        assert item['id'] not in mapping
        assert row(c,'select 1 from strategic_assets where id=?',(item['id'],))
    result=worker('material_aging',dict(state=json.loads(prior[0]) if prior else {},time=world_time,spawn=list(spawn),practices=list(practices),instances=list(mapping.values())))
    for asset,instance in result['spawned'].items():
        c.execute('insert into material_aging_assets values(?,?)',(int(asset),str(instance)))
        mapping[int(asset)]=str(instance)
    for asset,instance in mapping.items():
        c.execute('update strategic_assets set quality=? where id=?',(result['quality'][str(instance)],asset))
    payload=dump(result['state'])
    c.execute('insert into material_aging_state values(1,?,?,?) on conflict(id) do update set payload=excluded.payload,sha256=excluded.sha256,world_time=excluded.world_time',(payload,sha(payload),world_time))
    return result['quality']


def council_settlement(c,merchant,ledger_type,asset_type,worker,day,key,seller,buyer,offer,members,votes,target_stock=5):
    """Recover the council-gated native trade and independent conservation check.

    The caller owns action receipts and the surrounding transaction.
    """
    if not c.in_transaction:raise ValueError('Settlement requires an active transaction')
    if seller==buyer:raise ValueError('Distinct enterprises required')
    ids=(seller,buyer)
    def balances():
        result={}
        for i in ids:
            cash=val(c,'select cash from civilian_enterprises where id=?',(i,))
            food=val(c,'select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(i,))
            if cash!=int(cash) or food!=int(food):raise ValueError('Fractional balances require conversion')
            result[str(i)]={'coin':int(cash),'food':int(food)}
        return result
    before=balances()
    ledger=ledger_type()
    for i,b in before.items():ledger.open_account(i,{asset_type(k):v for k,v in b.items()})
    ledger.seal()
    vote=worker('council_vote',dict(members=members,votes=votes))
    price=val(c,'select unit_price from merchant_trade_offers where id=?',(offer,))
    if price<=0 or price!=int(price):raise ValueError('Invalid whole-unit price')
    price=int(price)
    qty=min(max(0,target_stock-before[str(buyer)]['food']),before[str(seller)]['food'],before[str(buyer)]['coin']//price)
    cid=None
    if vote=='adopted' and qty:
        ledger.transfer(str(buyer),str(seller),asset_type.COIN,qty*price,tick=day,reason=key)
        ledger.transfer(str(seller),str(buyer),asset_type.FOOD,qty,tick=day,reason=key)
        cid=merchant.create_trade_contract(c,buyer,offer,qty,metadata={'council_receipt':key})
        merchant.dispatch_trade_contract(c,cid)
        assert val(c,'select status from merchant_trade_contracts where id=?',(cid,))=='fulfilled'
    after=balances()
    assert after=={str(i):{k:ledger.balance(str(i),asset_type(k)) for k in ('coin','food')} for i in ids}
    assert all(sum(b[k] for b in before.values())==sum(b[k] for b in after.values()) for k in ('coin','food'))
    return dict(day=day,vote=vote,quantity=qty if cid else 0,contract=cid,before=before,after=after,price=price)


def metallurgy_order(c,craft,site,recipe,day,spec):
    """Submit a native production order for a configured smelting recipe.

    Recipe inputs and output must already match the physical specification.
    No stock is fabricated and the authoritative clock is not advanced.
    """
    if not c.in_transaction:raise ValueError('Production requires an active transaction')
    if not spec['ok'] or spec['iron']<=0:raise ValueError('Invalid smelting specification')
    order=craft.create_production_order(c,site,spec['iron'],recipe_id=recipe)
    craft.process_order(c,order,day)
    return metallurgy_progress(c,order)


def metallurgy_progress(c,order):
    status=row(c,'select status,blocked_reason from craft_production_orders where id=?',(order,))
    return dict(order=order,status=status[0],blocked_reason=status[1],consumed=val(c,'select coalesce(sum(quantity_consumed),0) from craft_input_reservations where order_id=?',(order,)),produced=val(c,'select coalesce(sum(quantity),0) from craft_output_lots where order_id=?',(order,)))


def competing_buyer_scores(runtime,character,world,memory,offers):
    """Recover loyalty versus financial pressure as native Aevum scoring."""
    from .characters import partner_expectation
    scores=[]
    for target,price in offers:
        projected={**character,'activity_preferences':{**character['activity_preferences'],'socialize':100*partner_expectation(memory,target)}}
        action={'name':str(target),'action_type':'socialize','satisfies':{'connection':40,'hunger':price*4}}
        scores.append((runtime.score_action(projected,world,action),target,price))
    return sorted(scores,reverse=True)


def competitive_procurement(c,opportunity,proposer,winner,contract_id,quantity,reward,good):
    """Present a native procurement proposal; acceptance remains a separate action."""
    if not c.in_transaction:raise ValueError('Procurement requires an active transaction')
    if winner is None:return None
    if quantity<=0 or reward<0:raise ValueError('Invalid procurement terms')
    pid=opportunity.create_proposal(c,proposer,'commission','trade',f'Competitive procurement {contract_id}',target_actor_id=winner,metadata={'external_contract':contract_id,'quantity':quantity,'reward':reward})
    opportunity.add_term(c,pid,'supply_commitment',value={'quantity':quantity,'good':good,'external_contract':contract_id})
    iid=opportunity.present_proposal(c,pid)
    return dict(proposal=pid,interaction=iid,actor=winner)


def reserve_procurement(economy,operate,actor,process,stock,quantity,tick,end):
    """Recover native PopSim time and stock reservations as one staged operation."""
    from copy import deepcopy
    if quantity<=0 or end<=tick:raise ValueError('Invalid reservation')
    staged=deepcopy(economy)
    for kind,target,qty in [('time',str(actor),1),('stock',stock,quantity)]:
        operate(staged,str(actor),process,tick,{'kind':'reserve','version':1,'terms':{'kind':kind,'target':target,'quantity':qty,'start':tick,'end':end}})
    return staged


def reconcile_procurement(c,contract_status):
    """Retire stale native drafts without changing accepted or fulfilled agreements."""
    if not c.in_transaction:raise ValueError('Reconciliation requires an active transaction')
    changes=[]
    for pid,cid in c.execute("select id,json_extract(metadata_json,'$.external_contract') from opportunity_proposals where status='draft' and json_extract(metadata_json,'$.external_contract') is not null order by id").fetchall():
        external=contract_status(cid)
        if external in ('accepted','fulfilled','expired','cancelled','failed'):
            c.execute("update opportunity_proposals set status='expired' where id=? and status='draft'",(pid,))
            changes.append(dict(proposal=pid,contract=cid,status=external))
    return changes


def restore_reservations(c,economy_type,tick):
    """Restore the shared native reservation projection, including pending conflicts."""
    from .state import sha
    if not row(c,"select 1 from sqlite_master where type='table' and name='procurement_reservations'"):return economy_type()
    saved=row(c,'select tick,payload,sha256 from procurement_reservations where id=1')
    if saved is None:return economy_type()
    if saved[0]>tick or sha(saved[1])!=saved[2]:raise ValueError('Invalid reservation checkpoint')
    return economy_type(**json.loads(saved[1]))


def persist_reservations(c,economy,tick):
    """Persist native PopSim state atomically with the authoritative transaction."""
    from .state import sha
    if not c.in_transaction:raise ValueError('Reservation persistence requires an active transaction')
    c.execute('create table if not exists procurement_reservations(id integer primary key check(id=1),tick integer not null,payload text not null,sha256 text not null)')
    prior=row(c,'select tick from procurement_reservations where id=1')
    if prior and prior[0]>tick:raise ValueError('Reservation clock reversal')
    payload=dump(asdict(economy))
    c.execute('insert into procurement_reservations values(1,?,?,?) on conflict(id) do update set tick=excluded.tick,payload=excluded.payload,sha256=excluded.sha256',(tick,payload,sha(payload)))


def expire_reservations(economy,tick):
    """Recover expiry at the authoritative tick, without advancing time."""
    expired=sorted(k for k,v in economy.reservations.items() if v['end']<=tick)
    for key in expired:del economy.reservations[key]
    return expired


def reconcile_work_lifecycle(runtime,c,board,day,em):
    """Recover the existing native expiry, escrow refund and output reclamation lifecycle."""
    for contract in board.live():
        if day>=contract.deadline_tick:
            w,m=runtime.projection(c);board._close(w,contract,runtime.Status.EXPIRED,runtime.Report())
            runtime.sync_ledger(c,w,m,contract.id,'escrow_refund')
            c.execute("update work_jobs set status='expired_pending' where contract=?",(contract.id,))
    runtime.save(c,board)
    # Reclaim completed output of expired jobs, never pay a lapsed contract or give away inputs.
    for j in c.execute("select j.*,o.status as order_status from work_jobs j join craft_production_orders o on o.id=j.order_id where j.status='expired_pending'").fetchall():
        if j['order_status']=='completed':
            ent=val(c,'select enterprise from work_sites where actor=?',(j['actor'],))
            assert runtime.qty(c,ent,2)>=2
            runtime.stock(c,ent,2,-2);runtime.stock(c,em,2,2)
            c.execute("update work_jobs set status='reclaimed' where contract=?",(j['contract'],));runtime.event(c,'expired_output_reclaimed',j['contract'],{'quantity':2,'order':j['order_id']})
    return board


def fulfil_work_job(runtime,c,action,a,board,contract,cid,em,ent,day):
    """Native delivery, conserved wage settlement and persistent learning."""
    j=row(c,'select * from work_jobs where contract=?',(cid,));assert j['actor']==a and j['status']=='processing'
    order=j['order_id'];assert val(c,'select status from craft_production_orders where id=?',(order,))=='completed'
    assert val(c,'select sum(quantity) from craft_output_lots where order_id=?',(order,))==contract.qty
    assert runtime.qty(c,ent,2)==contract.qty
    w,m=runtime.projection(c);before=runtime.accounts(c)[a];stock_before=runtime.qty(c,em,2);board.fulfil(w,cid,str(a))
    # No fabricated market time series: retain upstream delivery quantity plus real native before/after observation.
    contract.outcome={'hauled':contract.outcome['hauled'],'native_stock_before':stock_before,'native_stock_after':stock_before+contract.qty,'native_day':day,'analytics':'native stock observation; Questless seven-day analytics not connected'}
    runtime.sync_ledger(c,w,m,cid,'delivery_and_wage');runtime.save(c,board)
    assert runtime.accounts(c)[a]['cash']==before['cash']+contract.reward and runtime.qty(c,ent,2)==0
    c.execute("update work_jobs set status='fulfilled' where contract=?",(cid,))
    runtime.advance(c,1);pred=runtime.learn(c,action,a,'work:paid_shift')
    return {'status':'completed','contract':cid,'order':order,'wages_paid':contract.reward,'delivered':contract.qty,'before':before,'after':runtime.accounts(c)[a],'learning':pred}


def start_work_job(runtime,c,action,a,d,board,contract,cid,em,ent,site,raw,day):
    """Accept a funded contract and initiate native production using actual inputs."""
    assert runtime.eligible(c,a) and {k:v for k,v in d['work'].items() if k!='learned_work_preference'}==runtime.work_plan(c,a)
    w,m=runtime.projection(c);board.accept(w,cid,str(a));runtime.save(c,board)
    before=runtime.qty(c,em,raw);runtime.stock(c,em,raw,-2);runtime.stock(c,ent,raw,2)
    order=runtime.craft.create_production_order(c,site,2,due_day=contract.deadline_tick,metadata={'questless_contract':cid,'actor':a,'action':action})
    runtime.craft.process_order(c,order,day)
    assert val(c,'select status from craft_production_orders where id=?',(order,))=='in_progress'
    assert val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(order,))==2
    assert runtime.qty(c,ent,raw)==0 and runtime.qty(c,em,raw)==before-2
    c.execute("insert into work_jobs values(?,?,?,?,'processing')",(cid,a,order,action))
    runtime.event(c,'accepted_and_started',cid,{'actor':a,'order':order,'raw_reserved_consumed':2,'delivery_day':val(c,'select next_review_day from craft_production_orders where id=?',(order,)),'plan':d['work']})
    runtime.advance(c,1)
    return {'status':'in_progress','order':order,'contract':cid,'wages_paid':0}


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


if __name__=='__main__':main()
