"""Paid production and procurement on the exact scheduled campaign checkpoint.

Native craft and accounts remain authoritative. Questless board lifecycle is restored
from SQL on every transition; its posting policy is an explicit local job policy.
"""
from __future__ import annotations
import json,math
from dataclasses import asdict
from types import SimpleNamespace as N
from .runtime import Scheduler
from .state import digest,dump,row,val,data,sha,gameplay_digest

SCHEMA="""
create table if not exists work_config(id integer primary key check(id=1),parent text not null,employer integer references civilian_enterprises(id),escrow integer references civilian_enterprises(id),raw_good integer references market_goods(id),recipe integer references craft_recipes(id),location integer references locations(id),target integer not null);
create table if not exists work_sites(actor integer primary key references actors(id),enterprise integer unique references civilian_enterprises(id),site integer unique references production_sites(id));
create table if not exists work_contracts(id text primary key,payload text not null);
create table if not exists work_jobs(contract text primary key references work_contracts(id),actor integer references work_sites(actor),order_id integer unique references craft_production_orders(id),start_action text unique references sched_actions(id),status text not null);
create table if not exists work_events(id integer primary key,tick integer not null,kind text not null,contract text,payload text not null);
create table if not exists work_cooldowns(key text primary key,until_day integer not null);
"""
_ALL_LOCATIONS=object()


def native_cash(c,enterprise):
    return val(c,'select cash from civilian_enterprises where id=?',(enterprise,))


def native_stock_quantity(c,enterprise,good,*,location=_ALL_LOCATIONS,zero_missing=True):
    """Read native stock with the caller's scope and missing-stock convention."""
    aggregate='coalesce(sum(quantity),0)' if zero_missing else 'sum(quantity)'
    sql=f'select {aggregate} from commercial_stock where enterprise_id=? and good_id=?'
    args=(enterprise,good)
    if location is not _ALL_LOCATIONS:
        sql+=' and location_id=?';args+=(location,)
    return val(c,sql,args)


def transfer_cash(c,day,source,target,amount,kind,metadata,*,regional=False,contract=None):
    """Preserve the two historical ledger policies without duplicating writes."""
    cash=native_cash(c,source)
    assert math.isfinite(amount) and amount>0 and cash+(1e-8 if regional else 0)>=amount
    assert row(c,'select 1 from civilian_enterprises where id=?',(target,)), 'Missing target enterprise'
    tail=',updated_day=?' if regional else ''
    for enterprise,delta in ((source,-amount),(target,amount)):
        args=(delta,day,enterprise) if regional else (delta,enterprise)
        c.execute(f'update civilian_enterprises set cash=cash+?{tail} where id=?',args)
    columns='day,from_enterprise_id,to_enterprise_id,amount,transfer_kind'
    args=(day,source,target,amount,kind)
    if regional:
        columns+=',trade_contract_id';args+=(contract,)
    c.execute(f'insert into commercial_cash_transfers({columns},metadata_json) values('+','.join('?' for _ in range(len(args)+1))+')',
              (*args,dump(metadata)))


def procurement_balances(c, enterprises, *, policy="strict"):
    """Read native food/coin balances without mutating authoritative state.

    Historical fixtures retain raw or truncating reads; runtime rejects fractions.
    """
    if policy not in ("strict", "truncate", "raw"):
        raise ValueError("Unknown balance policy")
    result = {}
    for i in enterprises:
        cash=native_cash(c,i)
        food=native_stock_quantity(c,i,2,zero_missing=policy=='strict')
        if policy == "strict" and (cash != int(cash) or food != int(food)):
            raise ValueError('Fractional balances require conversion')
        result[str(i)] = dict(coin=cash, food=food) if policy == "raw" else dict(coin=int(cash), food=int(food))
    return result


def verify_procurement_ledger(after, ledger, asset_type, enterprises):
    """Compare specialist accounting with authoritative native balances."""
    assert after == {str(i): {k: ledger.balance(str(i), asset_type(k))
                             for k in ('coin', 'food')} for i in enterprises}


def load_historical_board(c, expected_day):
    """Restore a trusted legacy Questless snapshot after hash/calendar validation."""
    import pickle
    rows=c.execute('select * from integration_questless').fetchall()
    if len(rows)!=1:raise ValueError('Expected one historical board snapshot')
    day,blob,checksum=rows[0]
    if day!=expected_day:raise ValueError('Historical board calendar differs')
    if sha(blob)!=checksum:raise ValueError('Historical board checksum differs')
    return pickle.loads(blob),len(blob)


def fulfil_historical_procurement(world, board, contract, actor, check_board):
    """Fulfil an accepted specialist contract and validate its board.

    Acceptance, snapshot restoration, price checks and native settlement remain
    caller-owned because historical profiles place them at different boundaries.
    """
    board.fulfil(world, contract.id, actor)
    check_board(world, board)


_NO_TRADE_METADATA=object()


def create_dispatch_trade(c,merchant,buyer,offer,quantity,*,metadata=_NO_TRADE_METADATA,due_day=_NO_TRADE_METADATA):
    """Create and dispatch through native commerce, returning the actual shipment result."""
    if not math.isfinite(quantity) or quantity<=0:
        raise ValueError('Invalid trade quantity')
    options={}
    if due_day is not _NO_TRADE_METADATA:options['due_day']=due_day
    if metadata is not _NO_TRADE_METADATA:options['metadata']=metadata
    cid=merchant.create_trade_contract(c,buyer,offer,quantity,**options)
    return cid,merchant.dispatch_trade_contract(c,cid)


def dispatch_trade(c,merchant,buyer,offer,quantity,*,metadata=_NO_TRADE_METADATA,require_fulfilled=True,require_local=False):
    """Return a native contract ID, preserving local and historical fulfilment gates."""
    cid,shipment=create_dispatch_trade(c,merchant,buyer,offer,quantity,metadata=metadata)
    if require_local:assert shipment is None
    if require_fulfilled:assert val(c,'select status from merchant_trade_contracts where id=?',(cid,))=='fulfilled'
    return cid


def settle_native_trade(c, merchant, buyer, offer, quantity, metadata):
    return dispatch_trade(c,merchant,buyer,offer,quantity,metadata=metadata)


def offer_and_dispatch_trade(c,merchant,seller,buyer,stock,quantity,unit_price,*,offer_metadata=None,
                             contract_metadata=_NO_TRADE_METADATA,observer=None,require_fulfilled=True,require_local=False):
    """Create a priced native offer, optionally disclose it locally, and dispatch."""
    if not math.isfinite(quantity) or quantity<=0 or not math.isfinite(unit_price) or unit_price<0:
        raise ValueError('Invalid trade terms')
    options={} if offer_metadata is None else {'metadata':offer_metadata}
    offer=merchant.create_trade_offer(c,seller,stock,quantity,unit_price,**options)
    if observer is not None:merchant.observe_trade_offer(c,buyer,observer,offer)
    return dispatch_trade(c,merchant,buyer,offer,quantity,metadata=contract_metadata,
                          require_fulfilled=require_fulfilled,require_local=require_local)


def native_offer_trade(c, merchant, seller, buyer, stock, quantity, amount, *,
                       offer_metadata=None, require_fulfilled=True):
    """Historical total-price adapter, without inventing offer observation."""
    if not math.isfinite(quantity) or quantity<=0 or not math.isfinite(amount) or amount<0:
        raise ValueError('Invalid trade terms')
    return offer_and_dispatch_trade(c,merchant,seller,buyer,stock,quantity,amount/quantity,
                                    offer_metadata=offer_metadata,require_fulfilled=require_fulfilled)


def project_ledger_purchase(ledger,Asset,buyer,seller,quantity,total,*,tick,reason):
    """Record the two legs of a purchase in a specialist comparison ledger."""
    ledger.transfer(buyer,seller,Asset.COIN,total,tick=tick,reason=reason)
    ledger.transfer(seller,buyer,Asset.FOOD,quantity,tick=tick,reason=reason)


def ledger_entries(ledger):
    """Yield non-genesis entries with original journal sequence numbers."""
    return ((seq,entry) for seq,entry in enumerate(ledger.journal) if str(entry.kind)!='genesis')


def write_action_economy_journal(c,action,ledger):
    for seq,entry in ledger_entries(ledger):
        c.execute('insert into sched_economy_journal values(?,?,?)',(action,seq,dump(asdict(entry))))


def pair_totals(c,seller,buyer,good):
    """Read native combined cash and stock before/after a local settlement."""
    return [val(c,'select sum(cash) from civilian_enterprises where id in (?,?)',(seller,buyer)),
            val(c,'select sum(quantity) from commercial_stock where enterprise_id in (?,?) and good_id=?',(seller,buyer,good))]


def conditional_joint_purchase(c,merchant,choices,buyers,offer,quantity,*,consent='cooperate'):
    """Observe and dispatch only after all listed participants choose to cooperate.

    This is a consent gate, not a claim of simultaneous fulfilment. The caller
    controls the transaction and can reject non-fulfilled native contracts.
    """
    if not c.in_transaction:
        raise ValueError('Joint procurement requires an active transaction')
    if not buyers or set(choices)!=set(buyers):
        raise ValueError('Every buyer needs an explicit choice')
    if not all(choice==consent for choice in choices.values()):
        return []
    result=[]
    for actor,enterprise in buyers.items():
        merchant.observe_trade_offer(c,enterprise,actor,offer)
        contract=dispatch_trade(c,merchant,enterprise,offer,quantity,require_fulfilled=False)
        result.append(val(c,'select status from merchant_trade_contracts where id=?',(contract,)))
    return result


def local_actor_sellers(c,actor,location,accounts):
    """Iterate roster sellers physically present with their account stock."""
    return (a for a,v in sorted(accounts.items()) if a!=actor and v['food']>=2
            and v['location']==location==val(c,'select current_location_id from actors where id=?',(a,)))


def local_market_lot(c,location,good,market_filter):
    """Return the first eligible native commercial lot in deterministic order."""
    r=row(c,"select e.id,e.cash,s.quantity,s.id from commercial_stock s join civilian_enterprises e on e.id=s.enterprise_id "
           "where s.location_id=? and e.location_id=? and s.good_id=? and s.quantity>=2 "
           "and e.status in ('active','strained') and e.id not in (select enterprise from sched_accounts) "
           +market_filter+" order by e.id,s.id limit 1",(location,location,good))
    return None if r is None else dict(enterprise=r[0],native_cash=r[1],native_food=r[2],stock_id=r[3])


class AccountOperations:
    def accounts(self,c):
        out={}
        for a,e,g in c.execute('select actor,enterprise,food_good from sched_accounts order by actor'):
            cash,loc=tuple(row(c,'select cash,location_id from civilian_enterprises where id=?',(e,)))
            food=native_stock_quantity(c,e,g,location=loc)
            # Disallow fractional native balances rather than rounding or overwriting them.
            if cash!=int(cash) or food!=int(food):raise ValueError('Fractional accounting requires explicit unit conversion')
            out[a]=dict(enterprise=e,good=g,food=int(food),cash=int(cash),location=loc)
        return out
    def meal_view(self,c,actor,accounts):
        me=accounts[actor];loc=val(c,'select current_location_id from actors where id=?',(actor,))
        seller_id=next(local_actor_sellers(c,actor,loc,accounts),None)
        seller={'actor':seller_id,**accounts[seller_id]} if seller_id is not None else None
        if seller is None and not me['food']:
            # A locally observed native commercial stock lot, not newly minted food.
            # Whole-unit planning is separate from the untouched fractional residue.
            native=local_market_lot(c,loc,me['good'],self.market_filter())
            if native:
                seller=dict(actor=None,**native,cash=int(native['native_cash']),food=int(native['native_food']),good=me['good'],location=loc)
        if me['location']!=loc or (not me['food'] and (seller is None or me['cash']<4)):return None
        p=self.planning_person(c,actor)
        tick=self.clock(c)
        vals={'cash':me['cash'],'food':me['food'],'raw':0,'position':'bakery','shop_stock':seller['food'] if seller else 0,'household_food':0,'worker':False}
        from .runtime import perceived_state
        v=perceived_state(self.View,actor,tick,p,vals,[self.goal(str(actor),'nourishment','hunger',90,100,priority=10)],
            source='current native SQL observation at colocated market',budget=3,recipes=['purchase','prepare'],commitment={'due':tick+100,'fulfilled':True})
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
    def cash(self,c,e):return native_cash(c,e)
    def qty(self,c,e,g):return native_stock_quantity(c,e,g)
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
        for _,j in ledger_entries(L):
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
        from .runtime import perceived_state
        view=perceived_state(self.View,a,t,person,vals,[self.goal(str(a),'cash','paid shift',me['cash']+4,me['cash']+4,priority=10)],
            source='observed local escrow-funded job; input allocated on acceptance',budget=3,recipes=['shift'],commitment={'due':t+100,'fulfilled':False})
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
                    from .characters import read_actor_memory
                    n=read_actor_memory(self,c,a)
                    if n is not None:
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


def main(argv=None):
    from .runtime import scheduler_cli
    return scheduler_cli(argv,{'work':WorkScheduler},default_layer='work')


def material_aging_checkpoint(c):
    """Read and validate the native-asset mapping and specialist checkpoint in SQL."""
    if not c.in_transaction:raise ValueError('Material aging requires an active transaction')
    c.execute('create table if not exists material_aging_state(id integer primary key check(id=1),payload text not null,sha256 text not null,world_time integer not null)')
    c.execute('create table if not exists material_aging_assets(asset integer primary key references strategic_assets(id),instance text not null,native_instance text)')
    if 'native_instance' not in {r[1] for r in c.execute('pragma table_info(material_aging_assets)')}:
        c.execute('alter table material_aging_assets add column native_instance text')
    prior=row(c,'select payload,sha256,world_time from material_aging_state where id=1')
    if prior:assert sha(prior[0])==prior[1]
    mapping={}
    for asset,instance,native in c.execute('select asset,instance,native_instance from material_aging_assets'):
        value=json.loads(native) if native is not None else instance
        assert type(value) in (str,int) and str(value)==instance
        mapping[asset]=value
    assert prior or not mapping
    return (json.loads(prior[0]) if prior else {},prior[2] if prior else None,mapping)


def persist_material_aging(c,result,world_time,new_mapping=()):
    """Validate and commit a native Genesis projection within the caller's transaction."""
    _,prior_time,mapping=material_aging_checkpoint(c)
    if prior_time is not None and world_time<prior_time:raise ValueError('Material aging cannot reverse time')
    for asset,instance in dict(new_mapping).items():
        assert asset not in mapping
        assert row(c,'select 1 from strategic_assets where id=?',(asset,))
        assert type(instance) in (str,int)
        mapping[asset]=instance
        c.execute('insert into material_aging_assets(asset,instance,native_instance) values(?,?,?)',(asset,str(instance),dump(instance)))
    keys={str(value) for value in mapping.values()}
    assert len(keys)==len(mapping), 'Multiple native assets share a specialist instance'
    assert set(result['quality'])==keys, 'Incomplete or unexpected quality projection'
    assert result['state'], 'Missing saved specialist state'
    for asset,instance in mapping.items():
        quality=result['quality'][str(instance)]
        assert isinstance(quality,(int,float)) and not isinstance(quality,bool) and math.isfinite(quality) and 0<=quality<=100
        c.execute('update strategic_assets set quality=? where id=?',(quality,asset))
    payload=dump(result['state'])
    c.execute('insert into material_aging_state values(1,?,?,?) on conflict(id) do update set payload=excluded.payload,sha256=excluded.sha256,world_time=excluded.world_time',(payload,sha(payload),world_time))
    return result['quality']


def advance_material_aging(c,worker,world_time,spawn=(),practices=()):
    """Persist Genesis material state and project quality onto native assets atomically.

    Caller supplies an existing transaction and authoritative world time.
    Spawn entries use the native strategic asset ID as their stable ID.
    """
    state,prior_time,mapping=material_aging_checkpoint(c)
    if prior_time is not None and world_time<prior_time:raise ValueError('Material aging cannot reverse time')
    spawn=list(spawn);assert len({item['id'] for item in spawn})==len(spawn)
    for item in spawn:
        assert item['id'] not in mapping
        assert row(c,'select 1 from strategic_assets where id=?',(item['id'],))
    result=worker('material_aging',dict(state=state,time=world_time,spawn=spawn,practices=list(practices),instances=list(mapping.values())))
    assert set(result['spawned'])=={str(item['id']) for item in spawn}
    return persist_material_aging(c,result,world_time,{int(asset):instance for asset,instance in result['spawned'].items()})


def council_settlement(c,merchant,ledger_type,asset_type,worker,day,key,seller,buyer,offer,members,votes,target_stock=5,*,balance_policy="strict",after_trade=None):
    """Recover the council-gated native trade and independent conservation check.

    The caller owns action receipts and the surrounding transaction.
    """
    if not c.in_transaction:raise ValueError('Settlement requires an active transaction')
    if seller==buyer:raise ValueError('Distinct enterprises required')
    if balance_policy not in ('strict','truncate'):raise ValueError('Council ledger requires whole-unit policy')
    ids=(seller,buyer)
    def balances():return procurement_balances(c,ids,policy=balance_policy)
    before=balances()
    ledger=ledger_type()
    for i,b in before.items():ledger.open_account(i,{asset_type(k):v for k,v in b.items()})
    ledger.seal()
    vote=worker('council_vote',dict(members=members,votes=votes))
    price=val(c,'select unit_price from merchant_trade_offers where id=?',(offer,))
    if price<=0 or (balance_policy!='truncate' and price!=int(price)):raise ValueError('Invalid whole-unit price')
    if int(price)<=0:raise ValueError('Invalid whole-unit price')
    price=int(price)
    need=procurement_shortfall(before,seller,buyer,price,target_stock)
    qty=min(need['gap'],before[str(seller)]['food'],need['affordable'])
    cid=None
    if vote=='adopted' and qty:
        project_ledger_purchase(ledger,asset_type,str(buyer),str(seller),qty,qty*price,tick=day,reason=key)
        cid=settle_native_trade(c,merchant,buyer,offer,qty,{'council_receipt':key})
        if after_trade is not None:after_trade(cid)
    after=balances()
    verify_procurement_ledger(after,ledger,asset_type,ids)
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
    return dict(order=order,status=status[0],blocked_reason=status[1],**production_totals(c,order,zero_missing=True))


def buyer_offer_scores(score,character,world,memory,offers):
    """Recover loyalty versus financial pressure as native Aevum scoring."""
    from .characters import partner_expectation
    scores=[]
    for target,price in offers:
        projected={**character,'activity_preferences':{**character['activity_preferences'],'socialize':100*partner_expectation(memory,target)}}
        action={'name':str(target),'action_type':'socialize','satisfies':{'connection':40,'hunger':price*4}}
        scores.append((score(projected,world,action),target,price))
    return scores


def competitive_procurement(c,opportunity,proposer,winner,contract_id,quantity,reward,good):
    """Present a native procurement proposal; acceptance remains a separate action."""
    if not c.in_transaction:raise ValueError('Procurement requires an active transaction')
    if winner is None:return None
    pid=post_external_procurement(c,opportunity,proposer,winner,contract_id,quantity,reward,label='Competitive procurement')
    iid=present_procurement(c,opportunity,pid,contract_id,quantity,good)
    return dict(proposal=pid,interaction=iid,actor=winner)


def reservation_operation(economy,operate,actor,process,tick,kind,target,quantity,end):
    """Apply one native PopSim reservation with the caller's original interval."""
    return operate(economy,str(actor),process,tick,{'kind':'reserve','version':1,
        'terms':{'kind':kind,'target':target,'quantity':quantity,'start':tick,'end':end}})


def reserve_procurement(economy,operate,actor,process,stock,quantity,tick,end):
    """Recover native PopSim time and stock reservations as one staged operation."""
    from copy import deepcopy
    if not math.isfinite(quantity) or quantity<=0 or end<=tick:raise ValueError('Invalid reservation')
    staged=deepcopy(economy)
    for kind,target,qty in [('time',str(actor),1),('stock',stock,quantity)]:
        reservation_operation(staged,operate,actor,process,tick,kind,target,qty,end)
    return staged


def reject_reservation_conflicts(economy,operate,conflict_type,actor,process,tick,end,requests,*,snapshot=None):
    """Verify each competing reservation is refused without modifying its projection."""
    from copy import deepcopy
    if snapshot is None:snapshot=lambda e:deepcopy(e.reservations)
    before=snapshot(economy);failures=[]
    for kind,target,quantity in requests:
        try:
            reservation_operation(economy,operate,actor,process,tick,kind,target,quantity,end)
        except conflict_type as ex:
            assert snapshot(economy)==before
            failures.append(str(ex))
        else:raise AssertionError('conflict admitted')
    return failures


def historical_reservation_probe(c,actor,seller,buyer,ct,day,before):
    """Historical speculative local reservation and conflict checks, not an SQL trade."""
    from copy import deepcopy
    from popsim.resources import Economy
    from popsim.primitives import operate,DomainConflict,available
    a=str(actor)
    loc=str(val(c,'select current_location_id from actors where id=?',(actor,)))
    assert loc==str(val(c,'select location_id from civilian_enterprises where id=?',(buyer,)))
    key=f'food:{seller}'
    e=local_stock_projection(Economy,a,loc,key,before[str(seller)]['food'])
    tick=day*48
    e=reserve_procurement(e,operate,a,ct.id,key,ct.qty,tick,tick+1)
    failures=reject_reservation_conflicts(e,operate,DomainConflict,a,'competing',tick,tick+1,
        [('time',a,1),('stock',key,e.holdings[key]['quantity'])])
    assert available(e,key)==before[str(seller)]['food']-ct.qty
    return e,dict(actor=actor,tick=tick,reservations=deepcopy(e.reservations),rejected=failures)


def reconcile_procurement(c,contract_status,*,retire_nonopen=False):
    """Retire stale native drafts without changing accepted or fulfilled agreements."""
    if not c.in_transaction:raise ValueError('Reconciliation requires an active transaction')
    changes=[]
    for pid,cid in c.execute("select id,json_extract(metadata_json,'$.external_contract') from opportunity_proposals where status='draft' and json_extract(metadata_json,'$.external_contract') is not null order by id").fetchall():
        external=contract_status(cid)
        if (external!='open' if retire_nonopen else external in ('accepted','fulfilled','expired','cancelled','failed')):
            c.execute("update opportunity_proposals set status='expired' where id=? and status='draft'",(pid,))
            changes.append(dict(proposal=pid,contract=cid,status=external))
    return changes


def restore_reservations(c,economy_type,tick):
    """Restore the optional PopSim reservation projection, not native stock."""
    if not row(c,"select 1 from sqlite_master where type='table' and name='procurement_reservations'"):return economy_type()
    saved=row(c,'select tick,payload,sha256 from procurement_reservations where id=1')
    if saved is None:return economy_type()
    if saved[0]>tick or sha(saved[1])!=saved[2]:raise ValueError('Invalid reservation checkpoint')
    return economy_type(**json.loads(saved[1]))


def persist_reservations(c,economy,tick):
    """Persist optional PopSim projection state in the caller's world transaction."""
    if not c.in_transaction:raise ValueError('Reservation persistence requires an active transaction')
    c.execute('create table if not exists procurement_reservations(id integer primary key check(id=1),tick integer not null,payload text not null,sha256 text not null)')
    prior=row(c,'select tick,payload,sha256 from procurement_reservations where id=1')
    if prior:
        if prior[0]>tick:raise ValueError('Reservation clock reversal')
        if sha(prior[1])!=prior[2]:raise ValueError('Invalid reservation checkpoint')
    payload=dump(asdict(economy))
    c.execute('insert into procurement_reservations values(1,?,?,?) on conflict(id) do update set tick=excluded.tick,payload=excluded.payload,sha256=excluded.sha256',(tick,payload,sha(payload)))


def expire_reservations(economy,tick,*,preserve_order=False):
    """Recover expiry at the authoritative tick, without advancing time."""
    expired=[k for k,v in economy.reservations.items() if v['end']<=tick]
    if not preserve_order:expired.sort()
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






def historical_market_stat(Asset,price,unfilled=0):
    return N(market={Asset.FOOD:N(unfilled=unfilled)},produced_by_site={},produced={},prices={Asset.FOOD:price})


def historical_need_world(npcs,stats,ledger,tracker,balances,day,price,Asset,Profession):
    """Common historical Questless need projection, never authoritative world state."""
    cfg=N(transport_backlog_days=2,max_open=10,max_new_per_tick=2,npc_premium=1.,
          town_max_share=1.,urgency_step=0.,max_urgency=1.,min_reward=1,deadline_days=7,
          caravan_days=1,resolve_days=2,cooldown_days=2)
    return N(tick=day,npcs={n.id:n for n in npcs},npcs_in_order=lambda:npcs,npcs_by_profession=lambda x:[],
             stats=stats,config=N(contracts=cfg,professions={Profession.MERCHANT:N(equipment=None,crafts_per_day=0)},
                                  needs=N(food_per_day=1)),ledger=ledger,needs=tracker,guilds={},
             modifiers=N(shocks=[]),unit_price=lambda g:price,state_hash=lambda:sha(json.dumps(balances,sort_keys=True)))


def historical_procurement_world(before, ids, price, d):
    """Build the historical Questless projection; native balances remain authoritative."""
    from questless.contracts.needs import NeedTracker
    from questless.contracts.engine import ContractBoard
    from questless.sim.ledger import Asset, Ledger
    from questless.sim.entities import ESCROW, TOWN, OUTSIDE, Profession
    ledger=Ledger()
    for i in (ESCROW,TOWN,OUTSIDE):ledger.open_account(i,{})
    for i,b in before.items():ledger.open_account(i,{Asset(k):v for k,v in b.items()})
    ledger.seal()
    npc=[N(id=i,account=i,site_account=i,history=[],traits=N(patience=2,stock_days=6),
           profession=Profession.MERCHANT,guild_id=None,name=i) for i in ids]
    tracker=NeedTracker();board=ContractBoard()
    blank=historical_market_stat(Asset,price)
    w=historical_need_world(npc,[blank]*(d+1),ledger,tracker,before,d,price,Asset,Profession)
    return w, board, tracker, ledger, npc

def historical_procurement_observation(w, board, tracker, npc, ids, price, tick, current, blocked):
    """Generate one historical market observation without advancing native time."""
    from questless.sim.ledger import Asset
    from questless.contracts.engine import ContractTickReport
    from questless.contracts.validation import check_board
    w.tick=tick;gap=max(0,6-current[ids[1]]['food']);unfilled=min(gap,current[ids[1]]['coin']//price) if blocked else 0
    for n in npc:n.history.append(N(unmet={Asset.FOOD:gap if n.id==ids[1] else 0},unfilled={Asset.FOOD:unfilled if n.id==ids[1] else 0},unaffordable={},produced={},idle=0))
    stat=historical_market_stat(Asset,price,unfilled);w.stats=w.stats[:tick]+[stat];tracker.update(w);report=ContractTickReport();board.generate(w,report);check_board(w,board);return asdict(report)


def __getattr__(name):
    # Historical callers may still import these supply symbols from economy.
    if name in ('RegionalSupplyOperations','SUPPLY_PARENT','SUPPLY_SCHEMA','reconcile_supply_shipments'):
        from . import supply
        return getattr(supply,name)
    raise AttributeError(name)


def persist_historical_board(c,day,snapshot,*,mode):
    """Serialize the trusted legacy board tuple and checksum at the native day."""
    import pickle
    blob=pickle.dumps(snapshot,protocol=4)
    if mode=='insert':
        c.execute('insert into integration_questless values(?,?,?)',(day,blob,sha(blob)))
    elif mode=='replace':
        c.execute('update integration_questless set day=?,snapshot=?,sha256=?',(day,blob,sha(blob)))
    else:raise ValueError('Unknown board snapshot mode')
    return len(blob)


def local_stock_projection(economy_type,actor,location,key,quantity,*,resource='food'):
    """Construct the specialist reservation view from caller-supplied native stock."""
    e=economy_type();actor=str(actor);location=str(location)
    e.positions[actor]={'node':location}
    e.holdings[key]={'id':key,'owner':actor,'quantity':quantity,'resource':resource,'location':location,'carrier':None}
    return e


def post_external_procurement(c,opportunity,proposer,target,contract_id,quantity,reward,*,label):
    """Project a specialist contract into a native draft. No acceptance or trade."""
    if quantity<=0 or reward<0:raise ValueError('Invalid procurement terms')
    return opportunity.create_proposal(c,proposer,'commission','trade',f'{label} {contract_id}',
        target_actor_id=target,metadata={'external_contract':contract_id,'quantity':quantity,'reward':reward})


def present_procurement(c,opportunity,proposal,contract_id,quantity,good):
    """Add the external supply obligation and present the existing native draft."""
    if quantity<=0:raise ValueError('Invalid procurement quantity')
    opportunity.add_term(c,proposal,'supply_commitment',value={'quantity':quantity,'good':good,'external_contract':contract_id})
    return opportunity.present_proposal(c,proposal)


def open_procurement_contracts(contracts,*,good='food'):
    return [ct for ct in contracts if str(ct.status)=='open' and str(ct.good)==good]


def advance_quest_projection(c,quest,simulation,days=1,*,single_step=False):
    """Advance an independent historical projection in lockstep with native time.

    The projection is not a source of native inventory or campaign time.
    """
    if days<=0 or (single_step and days!=1):raise ValueError('Invalid projection interval')
    start=simulation.current_day(c);offset=start-quest.day
    if single_step:quest.step()
    else:quest.step(days)
    simulation.advance_connection(c,days)
    end=simulation.current_day(c)
    assert end==start+days==quest.day+offset
    return end


def save_quest_projection(quest,factory,path):
    """Save the legacy projection and verify the native specialist state hash."""
    quest.save(path)
    assert factory.load(path).summary()['state_hash']==quest.summary()['state_hash']
    return path.read_bytes()


def advance_procurement_projection(c,quest,simulation,contract_id,quantity,*,good='food'):
    day=advance_quest_projection(c,quest,simulation,single_step=True)
    if str(quest.contract(contract_id).status)=='accepted' and quest.player()['goods'].get(good,0)>=quantity:
        quest.deliver(contract_id)
    return day


def project_procurement_terminal(c,proposal,status,day,*,draft_expiry_only=False):
    """Legacy external terminal status synchronization for mapped proposals only.

    No specialist delivery is treated as a native economic settlement.
    """
    if status=='expired' and draft_expiry_only:
        c.execute("update opportunity_proposals set status='expired' where id=? and status='draft'",(proposal,))
    elif status in ('expired','fulfilled'):
        c.execute("update opportunity_proposals set status=?,fulfilled_day=case when ?='fulfilled' then ? else fulfilled_day end where id=? and status!=?",(status,status,day,proposal,status))
    if status=='fulfilled':
        c.execute("update opportunity_agreements set status='fulfilled',end_day=? where proposal_id=? and status='active'",(day,proposal))


def procurement_shortfall(balances,seller,buyer,price,target):
    """Derive need, affordability and missing supply from observed native balances."""
    if price<=0 or target<0:raise ValueError('Invalid need projection')
    b=balances[str(buyer)]
    gap=max(0,target-b['food']);affordable=int(b['coin']//price)
    return dict(gap=gap,affordable=affordable,unaffordable=max(0,gap-affordable),
                unfilled=max(0,min(gap,affordable)-balances[str(seller)]['food']))




def register_craft_order(c,craft,civilian,day,enterprise,good,key,name,inputs,quantity,*,output_quantity=None,capacity=300,efficiency=100,skilled_labor=100):
    """Register a caller-described production recipe/site and submit native order."""
    inputs=list(inputs)
    if not math.isfinite(quantity) or quantity<=0 or any(not math.isfinite(units) or units<=0 for _,_,units in inputs):raise ValueError('Invalid production quantities')
    if output_quantity is not None and (not math.isfinite(output_quantity) or output_quantity<=0):raise ValueError('Invalid recipe output')
    options={} if output_quantity is None else {'output_quantity':output_quantity}
    rid=craft.create_recipe(c,key,name,good,**options)
    for material,group,units in inputs:
        craft.add_recipe_input(c,rid,material,group_key=group,units_per_batch=units)
    site=civilian.add_production_site(c,enterprise,good,capacity_per_30=capacity,efficiency=efficiency,skilled_labor=skilled_labor)
    craft.bind_recipe_to_site(c,site,rid)
    oid=craft.create_production_order(c,site,quantity,recipe_id=rid)
    craft.process_order(c,oid,day)
    return oid


def production_totals(c,order,*,zero_missing=False):
    """Read native receipt amounts; legacy reports distinguish NULL from zero."""
    consumed=val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(order,))
    produced=val(c,'select sum(quantity) from craft_output_lots where order_id=?',(order,))
    return dict(consumed=(consumed if consumed is not None or not zero_missing else 0),
                produced=(produced if produced is not None or not zero_missing else 0))


def register_aging_assets(c,opportunity,spawned,specifications):
    """Map specialist instances to native strategic asset IDs without aliasing."""
    assert set(spawned)=={str(spec['id']) for spec in specifications}
    mapping={}
    for spec in specifications:
        instance=spawned[str(spec['id'])]
        options=dict(spec['options'])
        options['metadata']={**options.get('metadata',{}),'aging_instance':instance}
        asset=opportunity.register_asset(c,spec['kind'],spec['name'],**options)
        assert asset not in mapping
        mapping[asset]=instance
    assert len({str(x) for x in mapping.values()})==len(mapping)
    return mapping


def native_asset_quality_search(c,opportunity,actor,kind,mapping,*,minimum_quality):
    """Query native searchable assets; check mapped quality against the threshold."""
    sid=opportunity.create_search(c,actor,'asset',kind,min_quality=minimum_quality)
    found=opportunity.discover_search(c,sid)
    quality=dict(c.execute('select name,quality from strategic_assets where id in ('+
                          ','.join('?' for _ in mapping)+')',tuple(mapping)))
    assert len(quality)==len(mapping)
    eligible=[r['name'] for r in found]
    assert all(quality[name]>=minimum_quality for name in eligible if name in quality), 'Native search returned below-threshold fixture asset'
    return quality,eligible


if __name__=='__main__':main()
