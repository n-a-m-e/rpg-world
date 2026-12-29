"""Synthetic orchestration checks, not upstream economic simulation qualification."""
import dataclasses
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest

from migration.consolidated.economic_feedback import (causal,needs_chain,memory_chain,closed_loop,
    market_day,eligible_contracts,market_prices)
from rpg_world.state import digest
from tests.test_discovery_profiles import Memory


@dataclasses.dataclass
class Cause:
    tag:str


class Quest:
    def __init__(self,fixture):
        self.f=fixture;self.day=0;self.cash=100;self.food=0;self.status='open';self.shocks=[];self.config=N(contracts=N(caravan_days=2))
        self.ct=N(id='Q1',reason='shortage',qty=4,reward=16,good='food')
    def step(self,n=1):
        for _ in range(n):
            self.day+=1
            if self.status=='accepted' and self.day>=self.arrival:
                if self.f.expire:self.status='expired'
                else:self.food=4
    def shock(self,*a):self.shocks.append(a)
    def contracts(self,status=None):
        if not self.shocks and self.day>=49:return []
        return [self.ct] if status is None or status==self.status else []
    def run_until_contract(self):self.day+=1;return 'Q1'
    def contract(self,cid):
        assert cid=='Q1';self.ct.status=self.status;return self.ct
    def accept(self,cid):self.status='accepted';self.arrival=self.day+2
    def caravan(self,good,qty):self.cash-=8
    def deliver(self,cid):
        if self.f.fail_quest:raise ValueError('fixture failed delivery')
        assert self.status=='accepted' and self.food>=4
        self.status='fulfilled';self.food-=4;self.cash+=16
    def player(self):return {'coin':self.cash,'goods':{'food':self.food}}
    def verify(self,cid):return True
    def but_for(self,cid):return [Cause('crop loss')]
    def quote(self,cid):return N(source='caravan',cost=8,profit=8)
    def save(self,path):
        Path(path).write_text(json.dumps(self.summary()))
    def summary(self):return {'state_hash':f'{self.day}:{self.status}:{self.cash}','hungry_npcs':2}
    def prices(self):return {'food':2}
    def audit(self):return {'fixture':True}


class EconomicFeedbackTest(unittest.TestCase):
    def setUp(self):
        c=self.c=sqlite3.connect(':memory:');self.addCleanup(c.close);c.row_factory=sqlite3.Row
        c.executescript("""
        create table civilian_enterprises(id integer primary key,name,cash,location_id);
        insert into civilian_enterprises values(1,'seller',0,15);
        create table commercial_stock(id integer primary key,enterprise_id,location_id,good_id,quantity);
        insert into commercial_stock values(6,1,15,2,100);
        create table merchant_trade_contracts(id integer primary key,status,amount_paid,delivered_quantity);
        create table agriculture_fields(id,next_harvest_day,location_id);insert into agriculture_fields values(1,300,15);
        create table events(id integer primary key,kind,detail);
        """)
        self.expire=False;self.fail_quest=False;self.fail_trade=False;self.factor=1;self.shocks=[];self.quotes=[];self.quests=[];self.trades=[];self.history=[];self.memory=[];self.market_steps=[];self.one_ticks={}
        def scenario(path):
            s=Quest(self);self.quests.append(s);return s
        Simulation=N(from_scenario=scenario,load=lambda path:N(summary=lambda:json.loads(Path(path).read_text())))
        def configure(c,loc,climate_label):self.factor=1
        def condition(c,loc,key,label,day,**kw):
            self.factor=kw['production_factor'];self.shocks.append((loc,key,label,day,kw))
        ecology=N(configure_environment=configure,add_environmental_condition=condition)
        def stock(c,ent,loc,good,qty,day):
            return c.execute('insert into commercial_stock(enterprise_id,location_id,good_id,quantity) values(?,?,?,?)',(ent,loc,good,qty)).lastrowid
        agriculture=N(_resolve_field=lambda c,f,d:{'actual':100*self.factor},_stock_upsert=stock)
        def enterprise(c,name,kind,location_id,cash,owner_actor_id=None):
            return c.execute('insert into civilian_enterprises(name,cash,location_id) values(?,?,?)',(name,cash,location_id)).lastrowid
        civilian=N(create_enterprise=enterprise)
        def offer(c,seller,stock,qty,price,**kw):
            self.trades.append((seller,stock,qty,price,kw));return len(self.trades)
        def contract(c,buyer,offer,qty):
            seller,stock,qty2,price,kw=self.trades[offer-1];self.assertEqual(qty,qty2)
            return c.execute("insert into merchant_trade_contracts(status,amount_paid,delivered_quantity) values('pending',?,?)",(qty*price,qty)).lastrowid
        def dispatch(c,cid):
            seller,stockid,qty,price,kw=self.trades[-1]
            buyer=c.execute('select max(id) from civilian_enterprises').fetchone()[0]
            if c.execute('select name from civilian_enterprises where id=?',(seller,)).fetchone()[0]=='Experiment supplier':
                buyer=c.execute("select id from civilian_enterprises where name='Experiment adventurer'").fetchone()[0]
            if self.fail_trade:return
            amount=qty*price
            c.execute('update civilian_enterprises set cash=cash-? where id=?',(amount,buyer))
            c.execute('update civilian_enterprises set cash=cash+? where id=?',(amount,seller))
            good,loc=c.execute('select good_id,location_id from commercial_stock where id=?',(stockid,)).fetchone()
            c.execute('update commercial_stock set quantity=quantity-? where id=?',(qty,stockid))
            existing=c.execute('select id from commercial_stock where enterprise_id=? and good_id=?',(buyer,good)).fetchone()
            if existing:c.execute('update commercial_stock set quantity=quantity+? where id=?',(qty,existing[0]))
            else:stock(c,buyer,loc,good,qty,0)
            c.execute("update merchant_trade_contracts set status='fulfilled' where id=?",(cid,))
        merchant=N(create_trade_offer=offer,create_trade_contract=contract,dispatch_trade_contract=dispatch)
        def score(char,world,action):
            return {'action':action['name'],'score':50 if action['name']=='decline' else char['activity_preferences']['train']+char['needs']['hunger']/10}
        def factory():
            n=Memory();self.memory.append(n);return n
        def config(**kw):return kw
        def market(config):
            class Market:
                def __init__(self):
                    self.urban=N(daily_need=10,need_per_capita_year=100)
                    self.log={'ask_mean':[]}
                def step(self):
                    self.factors.append(self.urban.need_per_capita_year)
                    self.log['ask_mean'].append(200 if config['yield_overrides'][1]==.4 else 100)
                def run(self):return {'ask_mean':[200 if config['yield_overrides'][1]==.4 else 100]*730}
            m=Market();m.factors=[];self.market_steps.append(m.factors);return m
        def history_store(path,manifest):
            self.history.append((path,manifest))
            class Store:
                def __enter__(inner):return inner
                def __exit__(inner,*a):pass
                def load_state(inner):return N(arrays={'cohorts':N(sum=lambda:100)})
                def ledger(inner,year):return {'food_produced':[4,5],'food_consumed':[3,5]}
                def validate(inner,deep):return {'ok':True,'events_checked':2}
            return Store()
        def manifest(**kwargs):return kwargs
        def log(c,event):return c.execute('insert into events(kind,detail) values(?,?)',(event[0][1],event[0][3])).lastrowid
        simulation=N(current_day=lambda c:299,SimEvent=lambda *a,**kw:(a,kw),log_event=log)
        def sim_load(path):
            key=Path(path).name;t=self.one_ticks.get(key,0)
            m=N(tick=t,being=N(s=N(needs={'survival':.2,'safety':.2})))
            def apply(effect):
                e=effect['effect'];m.being.s.needs[e['need']]+=e['delta']
            m._apply_event_effect=apply;m.director=N(force_custom=lambda *a,**kw:None)
            def dominant(needs):
                k=max(needs,key=needs.get);return k,needs[k]
            m.brain=N(needs=N(dominant=dominant))
            def tick():
                m.tick+=1;return {'action':'test'}
            m.tick_once=tick;m.save=lambda:self.one_ticks.update({key:m.tick})
            return m
        self.api=N(Simulation=Simulation,ecology=ecology,agriculture=agriculture,civilian=civilian,merchant=merchant,
                   score_self_directed_action=score,NAc=factory,Valence=N(POSITIVE='pos',NEGATIVE='neg'),
                   D1Config=config,D1Sim=market,V3={},RunStore=N(create=history_store),make_manifest=manifest,
                   simulate=lambda hs,years:{'population':101,'state_hash':'fixture'},simulation=simulation,SimModel=N(load=sim_load))

    def test_causal_replay_and_report_separate_native_settlement_on_error(self):
        with TemporaryDirectory() as d:
            p=Path(d);self.c.execute('begin immediate')
            r=causal(self.c,self.api,p/'scenario',p,1,{'type':'HAIL'},None)
            self.assertEqual(r,{'harvest':100,'ratio':1,'contracts':0});self.c.rollback()
            self.c.execute('begin immediate');self.fail_quest=True
            r=causal(self.c,self.api,p/'scenario',p,.4,{'type':'HAIL'},100)
            self.assertEqual(r['ratio'],.4);self.assertIn('quest_error',r);self.assertNotIn('quest_status',r)
            self.assertEqual(r['settlement']['before'],r['settlement']['after'])
            self.assertEqual(r['settlement']['row']['status'],'fulfilled')
            self.assertEqual(self.trades[-1][-1],{'metadata':{'questless_id':'Q1'}})
            self.assertEqual(r['counterfactual'],[{'tag':'crop loss'}])
            self.assertTrue((p/'quest.save').exists());self.c.rollback()

    def test_needs_chain_accept_decline_and_history_proxy(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            with sqlite3.connect(p/'one.db') as c:c.execute('create table fixture(x)')
            before=(p/'one.db').read_bytes()
            for name,need,expected in [('decline','safety',0),('accept','survival',4)]:
                with self.subTest(name=name):
                    self.c.execute('begin immediate')
                    r=needs_chain(self.c,self.api,p/'scenario',p,name,.4,need,{'type':'HAIL'},100,p/'one.db')
                    self.assertEqual(r['delivered'],expected)
                    self.assertEqual(r['psychology']['adapter_accept'],bool(expected))
                    self.assertAlmostEqual(r['history_yield_factor'],.4+expected/100)
                    self.assertEqual(r['history']['food_produced'],9);self.assertEqual(r['history']['events'],2)
                    self.assertEqual(r['psychology']['restored_tick'],2 if expected else 1)
                    self.assertEqual((p/'one.db').read_bytes(),before)
                    self.c.rollback()

    def test_memory_chain_keeps_history_factor_and_learning_branches(self):
        with TemporaryDirectory() as d:
            p=Path(d);market=market_prices(self.api);self.assertEqual(market,{1:100.,.4:200.})
            for name,positive,expected in [('bad_memory',False,0),('good_memory',True,4)]:
                with self.subTest(name=name):
                    self.c.execute('begin immediate');self.trades.clear()
                    r=memory_chain(self.c,self.api,p/'scenario',p,name,.4,positive,market)
                    self.assertEqual(r['delivered'],expected);self.assertEqual(r['price_index'],2)
                    self.assertEqual(r['hunger'],60)
                    self.assertEqual(self.history[-1][1]['overrides'],{'food_yield':.4})
                    self.assertEqual(r['decision'],'accept' if positive else 'decline')
                    self.assertEqual('updated_memory' in r,positive)
                    self.assertEqual(len(self.trades),int(positive))
                    if positive:self.assertEqual(self.trades[-1][-1],{})
                    self.c.rollback()

    def test_contract_filter_and_market_restore(self):
        bad=[N(id='wrong_good',good='ore'),N(id='no_quote',good='food'),N(id='expensive',good='food'),N(id='loss',good='food'),N(id='local',good='food')]
        good=N(id='good',good='food');quotes={'no_quote':None,'expensive':N(source='caravan',cost=101,profit=1),'loss':N(source='caravan',cost=1,profit=0),'local':N(source='shop',cost=1,profit=1),'good':N(source='caravan',cost=2,profit=1)}
        s=N(contracts=lambda _:bad+[good],quote=lambda cid:quotes[cid],player=lambda:{'coin':100})
        self.assertEqual([x.id for x,_ in eligible_contracts(s)],['good'])
        u=N(daily_need=10,need_per_capita_year=100)
        m=N(urban=u,step=lambda:self.assertEqual(u.need_per_capita_year,50))
        self.assertEqual(market_day(m,100),5);self.assertEqual(u.need_per_capita_year,100)
        def fail():raise RuntimeError('market error')
        m.step=fail
        with self.assertRaises(RuntimeError):market_day(m,3)
        self.assertEqual(u.need_per_capita_year,100)

    def test_closed_loop_control_adaptive_delivery_and_expiry(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            for name,enabled,expire,expected in [('control',False,False,0),('adaptive',True,False,4),('expired',True,True,0)]:
                with self.subTest(name=name):
                    self.c.execute('begin immediate');self.expire=expire;self.trades.clear()
                    r=closed_loop(self.c,self.api,p/'scenario',p,name,enabled,days=5)
                    self.assertEqual(r['delivered'],expected);self.assertEqual(r['attempts'],int(enabled))
                    self.assertEqual(r['total_cash'],10100);self.assertEqual(r['total_stock'],10000)
                    self.assertEqual(r['daily'][3]['market_demand_offset'],expected)
                    self.assertEqual(len(self.trades),2 if expected else 0)
                    self.assertEqual(len(self.market_steps[-1]),370)
                    if enabled:
                        self.assertEqual([e['outcome'] for e in r['events']],['accepted','expired' if expire else 'delivered'])
                        self.assertEqual(r['daily'][-1]['memory'],.2 if expire else .8)
                    self.c.rollback()

    def test_closed_loop_native_failure_rejected_and_rollback(self):
        before=digest(self.c);self.fail_trade=True
        with TemporaryDirectory() as d:
            with self.assertRaises(AssertionError):
                with self.c:
                    self.c.execute('begin immediate')
                    closed_loop(self.c,self.api,Path(d)/'scenario',Path(d),'failure',True,days=4)
        self.assertEqual(digest(self.c),before)

    def test_default_90_day_market_loop_shocks_and_snapshot(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            self.c.execute('begin immediate')
            r=closed_loop(self.c,self.api,p/'scenario',p,'adaptive',True)
            self.assertEqual(len(r['daily']),90)
            self.assertEqual([x['day'] for x in r['daily']],list(range(1,91)))
            self.assertEqual(self.quests[-1].shocks,[('site_output',.4,25,'crop loss 14','farms'),('site_output',.4,25,'crop loss 49','farms')])
            self.assertEqual(len(self.market_steps[-1]),455)
            self.assertEqual(r['daily'][3]['market_demand_offset'],4)
            self.assertEqual(r['daily'][4]['market_demand_offset'],0)
            self.assertEqual(json.loads((p/'adaptive.quest.save').read_text()),r['summary'])
            self.assertEqual(json.loads((p/'adaptive.memory.json').read_text())['value'],.8)
            self.c.rollback()
