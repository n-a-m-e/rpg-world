"""Paid production and procurement on the exact scheduled campaign checkpoint.

Native craft and accounts remain authoritative. Questless board lifecycle is restored
from SQL on every transition; its posting policy is an explicit local job policy.
"""
from __future__ import annotations
import argparse,json,math,re,tempfile
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace as N
from .runtime import Scheduler
from .state import backup,connect,digest,dump,row,val,data,sha

def gameplay_digest(c):
    # Preserve the native audit timestamps in SQL; exclude them only for replay comparison.
    prefixes=('INSERT INTO "enterprise_accounts" VALUES(', 'INSERT INTO "events" VALUES(', 'INSERT INTO "world_state" VALUES(', 'INSERT INTO "process_execution_log" VALUES(', 'INSERT INTO "interactions" VALUES(', 'INSERT INTO "interaction_actions" VALUES(')
    lines=[]
    for st in c.iterdump():
        if st.startswith(prefixes):
            st=re.sub(r",'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'\);$"," ,'AUDIT_TIME');",st)
        lines.append(st)
    return sha('\n'.join(lines))

SCHEMA="""
create table if not exists work_config(id integer primary key check(id=1),parent text not null,employer integer references civilian_enterprises(id),escrow integer references civilian_enterprises(id),raw_good integer references market_goods(id),recipe integer references craft_recipes(id),location integer references locations(id),target integer not null);
create table if not exists work_sites(actor integer primary key references actors(id),enterprise integer unique references civilian_enterprises(id),site integer unique references production_sites(id));
create table if not exists work_contracts(id text primary key,payload text not null);
create table if not exists work_jobs(contract text primary key references work_contracts(id),actor integer references work_sites(actor),order_id integer unique references craft_production_orders(id),start_action text unique references sched_actions(id),status text not null);
create table if not exists work_events(id integer primary key,tick integer not null,kind text not null,contract text,payload text not null);
create table if not exists work_cooldowns(key text primary key,until_day integer not null);
"""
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
        assert n>0 and self.cash(c,src)>=n
        for e,d in [(src,-n),(dst,n)]:c.execute('update civilian_enterprises set cash=cash+? where id=?',(d,e))
        c.execute('insert into commercial_cash_transfers(day,from_enterprise_id,to_enterprise_id,amount,transfer_kind,metadata_json) values(?,?,?,?,?,?)',(self.sim.current_day(c),src,dst,n,kind,dump({'questless_contract':cid})))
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
        for contract in board.live():
            if day>=contract.deadline_tick:
                w,m=self.projection(c);board._close(w,contract,self.Status.EXPIRED,self.Report())
                self.sync_ledger(c,w,m,contract.id,'escrow_refund')
                c.execute("update work_jobs set status='expired_pending' where contract=?",(contract.id,))
        self.save(c,board)
        # Reclaim completed output of expired jobs, never pay a lapsed contract or give away inputs.
        for j in c.execute("select j.*,o.status as order_status from work_jobs j join craft_production_orders o on o.id=j.order_id where j.status='expired_pending'").fetchall():
            if j['order_status']=='completed':
                ent=val(c,'select enterprise from work_sites where actor=?',(j['actor'],))
                assert self.qty(c,ent,2)>=2
                self.stock(c,ent,2,-2);self.stock(c,em,2,2)
                c.execute("update work_jobs set status='reclaimed' where contract=?",(j['contract'],));self.event(c,'expired_output_reclaimed',j['contract'],{'quantity':2,'order':j['order_id']})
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
        cfg=self.cfg(c);me=self.accounts(c)[a];ch=data(c,'select payload from explore_minds where actor=?',(a,))
        person=self.new_person(str(a));person['condition'].update(nourishment=100-ch['needs']['hunger'],rest=100-ch['needs']['fatigue'])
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
                        assert sha(mem[0])==mem[1]
                        n=self.api.NAc()
                        with tempfile.TemporaryDirectory() as tmp:
                            p=Path(tmp)/'memory.json';p.write_bytes(mem[0]);n.load(str(p),apply_decay=False)
                        links=n.get_links_for_event('work:paid_shift')
                        if links:
                            ch.setdefault('activity_preferences',{})['work']=100*links[0].predicted_value
                            plan['learned_work_preference']=ch['activity_preferences']['work']
                    # Anticipated ability to afford food, not immediate nutritional recovery.
                    name='work:start:'+open_contract.id
                    d['scores'][name]=self.api.score_self_directed_action(ch,{'day':t//48,'hour':t%48//2},{'name':name,'action_type':'work','satisfies':{'hunger':23}})['score']
                    d['selected']=max(d['scores'],key=lambda k:(d['scores'][k],k));d['work']=plan
        return d
    def job_action(self,c,action,a,d):
        _,verb,cid=d['selected'].split(':');board=self.board(c);contract=board.contracts[cid];cfg=self.cfg(c);em=cfg['employer'];raw=cfg['raw_good']
        ent,site=tuple(row(c,'select enterprise,site from work_sites where actor=?',(a,)));day=self.sim.current_day(c)
        assert d['location']==cfg['location']==val(c,'select current_location_id from actors where id=?',(a,))
        if verb=='start':
            assert self.eligible(c,a) and {k:v for k,v in d['work'].items() if k!='learned_work_preference'}==self.work_plan(c,a)
            w,m=self.projection(c);board.accept(w,cid,str(a));self.save(c,board)
            before=self.qty(c,em,raw);self.stock(c,em,raw,-2);self.stock(c,ent,raw,2)
            order=self.craft.create_production_order(c,site,2,due_day=contract.deadline_tick,metadata={'questless_contract':cid,'actor':a,'action':action})
            self.craft.process_order(c,order,day)
            assert val(c,'select status from craft_production_orders where id=?',(order,))=='in_progress'
            assert val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(order,))==2
            assert self.qty(c,ent,raw)==0 and self.qty(c,em,raw)==before-2
            c.execute("insert into work_jobs values(?,?,?,?,'processing')",(cid,a,order,action))
            self.event(c,'accepted_and_started',cid,{'actor':a,'order':order,'raw_reserved_consumed':2,'delivery_day':val(c,'select next_review_day from craft_production_orders where id=?',(order,)),'plan':d['work']})
            self.advance(c,1)
            return {'status':'in_progress','order':order,'contract':cid,'wages_paid':0}
        j=row(c,'select * from work_jobs where contract=?',(cid,));assert j['actor']==a and j['status']=='processing'
        order=j['order_id'];assert val(c,'select status from craft_production_orders where id=?',(order,))=='completed'
        assert val(c,'select sum(quantity) from craft_output_lots where order_id=?',(order,))==contract.qty
        assert self.qty(c,ent,2)==contract.qty
        w,m=self.projection(c);before=self.accounts(c)[a];stock_before=self.qty(c,em,2);board.fulfil(w,cid,str(a))
        # No fabricated market time series: retain upstream delivery quantity plus real native before/after observation.
        contract.outcome={'hauled':contract.outcome['hauled'],'native_stock_before':stock_before,'native_stock_after':stock_before+contract.qty,'native_day':day,'analytics':'native stock observation; Questless seven-day analytics not connected'}
        self.sync_ledger(c,w,m,cid,'delivery_and_wage');self.save(c,board)
        assert self.accounts(c)[a]['cash']==before['cash']+contract.reward and self.qty(c,ent,2)==0
        c.execute("update work_jobs set status='fulfilled' where contract=?",(cid,))
        self.advance(c,1);pred=self.learn(c,action,a,'work:paid_shift')
        return {'status':'completed','contract':cid,'order':order,'wages_paid':contract.reward,'delivered':contract.qty,'before':before,'after':self.accounts(c)[a],'learning':pred}
    def advance(self,c,n,sleep_actor=None,skip_actor=None):
        old=self.sim.current_day(c)
        super().advance(c,n,sleep_actor,skip_actor)
        if self.sim.current_day(c)!=old and row(c,"select 1 from sqlite_master where name='work_config'"):
            self.refresh(c,post=False)
    def step(self,c,action,actor=None,dc=12):
        if not row(c,'select 1 from sched_actions where id=?',(action,)):self.refresh(c)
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
def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--db',required=True);s=p.add_subparsers(dest='cmd',required=True)
    i=s.add_parser('install');i.add_argument('--base',required=True)
    r=s.add_parser('run');r.add_argument('--count',type=int,default=10);r.add_argument('--prefix',required=True)
    a=s.add_parser('step');a.add_argument('id');a.add_argument('--actor',type=int)
    s.add_parser('verify');a=p.parse_args();w=WorkScheduler(a.sources)
    if a.cmd!='install' and Path(a.db).is_file():
        with connect(a.db) as c:
            if row(c,"select 1 from sqlite_master where name='story_config'"):
                p.error('Use story.py for this campaign; old work CLI is disabled.')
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
if __name__=='__main__':main()
