from rpg_world.supply import reconcile_supply_shipments
from rpg_world.economy import native_cash, native_stock_quantity
"""Routine supply verification."""
import dataclasses
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
import unittest
from tests.scenarios.economic_feedback import (causal,needs_chain,memory_chain,closed_loop,
    market_day,eligible_contracts,market_prices)
from rpg_world.state import digest
from tests.fixtures import Memory, Quest
import subprocess
import sys
import tempfile
from tests.scenarios.economic_feedback import (integration_trade,integration_history,
    integration_weather,integration_decision,everfeld_market,agrarian_projection)
import contextlib
import io
from types import SimpleNamespace
from unittest.mock import patch
from rpg_world import information,supply
from rpg_world.supply import RegionalSupplyOperations
from rpg_world.state import connect, val

# Economic feedback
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

# External integration profiles
ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'tests/scenarios/economic_feedback.py'

MERCHANT="""
import json
def create_trade_offer(c,seller,stock,qty,price,**kw):
    if qty>c.execute('select quantity from commercial_stock where id=?',(stock,)).fetchone()[0]:
        c.execute("insert into rejected_attempts values('offer')")
        raise ValueError('insufficient stock')
    return c.execute('insert into offers(seller,stock,qty,price,metadata) values(?,?,?,?,?)',
                     (seller,stock,qty,price,json.dumps(kw.get('metadata')))).lastrowid
def create_trade_contract(c,buyer,offer,qty):
    return c.execute("insert into merchant_trade_contracts(buyer,offer,status,amount_paid,delivered_quantity) values(?,?,'pending',0,0)",(buyer,offer)).lastrowid
def dispatch_trade_contract(c,cid):
    buyer,offer,status=c.execute('select buyer,offer,status from merchant_trade_contracts where id=?',(cid,)).fetchone()
    if status=='fulfilled':
        c.execute("insert into rejected_attempts values('dispatch')")
        raise ValueError('duplicate dispatch')
    seller,stock,qty,price=c.execute('select seller,stock,qty,price from offers where id=?',(offer,)).fetchone()
    loc,good=c.execute('select location_id,good_id from commercial_stock where id=?',(stock,)).fetchone()
    c.execute('update civilian_enterprises set cash=cash-? where id=?',(qty*price,buyer))
    c.execute('update civilian_enterprises set cash=cash+? where id=?',(qty*price,seller))
    c.execute('update commercial_stock set quantity=quantity-? where id=?',(qty,stock))
    c.execute('insert into commercial_stock(enterprise_id,location_id,good_id,quantity) values(?,?,?,?)',(buyer,loc,good,qty))
    c.execute("update merchant_trade_contracts set status='fulfilled',amount_paid=?,delivered_quantity=? where id=?",(qty*price,qty,cid))
"""
CIVILIAN="""
def create_enterprise(c,name,kind,location_id,cash):
    assert kind=='merchant_house'
    return c.execute('insert into civilian_enterprises(name,location_id,cash) values(?,?,?)',(name,location_id,cash)).lastrowid
"""
POP="""
def transfer_population(c,a,b,n,reason,metadata):
    assert reason=='external test migration'
    c.execute('update background_population_sources set population_estimate=population_estimate-? where id=?',(n,a))
    c.execute('update background_population_sources set population_estimate=population_estimate+? where id=?',(n,b))
    return c.execute('insert into migrations(external_id) values(?)',(metadata['external_id'],)).lastrowid
"""
ECOLOGY="""
import json
def configure_environment(c,loc,climate_label):
    assert climate_label=='test'
    c.execute('insert into environments values(?,?)',(loc,climate_label))
def add_environmental_condition(c,loc,key,label,day,*,end_day,production_factor,metadata):
    assert (key,label,day,end_day)==('hail','Genesis hail',300,300)
    c.execute('insert into conditions values(?,?,?,?,?)',(loc,day,end_day,production_factor,json.dumps(metadata)))
def production_factor(c,loc,day,good):
    row=c.execute('select factor from conditions where loc=? and start<=? and end>=?',(loc,day,day)).fetchone()
    return row[0] if row else 1
"""
AGRICULTURE="""
from engine.ecology import production_factor
def _resolve_field(c,field,day):
    actual=100*production_factor(c,field['location_id'],day,'food')
    c.execute('insert into harvests values(?,?)',(day,actual))
    return {'actual':actual}
"""
VILLAGE="""
import json
def create_building(c,name,kind,location_id,metadata):
    assert (kind,location_id)==('other',51)
    return c.execute('insert into buildings(name,metadata) values(?,?)',(name,json.dumps(metadata))).lastrowid
"""
GATEWAY="""
import json
def set_model_config(c,packet_dir):
    c.execute('insert into config values(?)',(packet_dir,))
def create_decision_request(c,actor,mode,provider):
    assert (actor,mode,provider)==(99,'ACTIVE','chatgpt')
    opts=[dict(candidate_key='first',action_kind='hold',utility_hint=8),dict(candidate_key='tie',action_kind='social',utility_hint=8),dict(candidate_key='third',action_kind='rest',utility_hint=1)]
    rid=c.execute('insert into model_requests(input_json) values(?)',(json.dumps(dict(candidate_options=opts)),)).lastrowid
    return {'request_id':rid}
def import_response(c,rid,raw):
    response=json.loads(raw)
    assert response['request_id']==rid and response['task_type']=='npc_decision'
    c.execute('update model_requests set response=? where id=?',(raw,rid))
def apply_model_request(c,rid):
    key=json.loads(c.execute('select response from model_requests where id=?',(rid,)).fetchone()[0])['proposal']['candidate_key']
    c.execute('update model_requests set applied=? where id=?',(key,rid))
    return {'applied':key}
"""
SIMULATION="""
from collections import namedtuple
SimEvent=namedtuple('SimEvent','day kind title data source_actor_id visibility')
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def log_event(c,e):return c.execute('insert into events(day,kind,title,data,actor,visibility) values(?,?,?,?,?,?)',e).lastrowid
def advance_connection(c,n):
    c.execute('update calendar set day=day+?',(n,))
    for pid,rate in c.execute('select pid,rate from processes'):
        c.execute('update political_polities set stability=stability+? where id=?',(rate*n/30,pid))
"""
POLITICS="""
def add_political_process(c,pid,kind,rate_per_30_days,threshold,cadence_days,notes):
    assert (kind,threshold,cadence_days,notes)==('stability',10,30,'Agrarian scenario pressure projection')
    c.execute('insert into processes values(?,?)',(pid,rate_per_30_days))
"""
AGRARIAN="""
from types import SimpleNamespace as Institution
class AgrarianSimulation:
    def __init__(self,households,seed,institution):
        assert (households,seed,institution.uprising_threshold)==(120,7,1.1)
        self.institution=institution
        self.households=[Institution(land=2)]*households
    def step(self,n):assert n==50
    def metrics(self):return {'uprising_pressure':self.institution.tax_rate+self.institution.rent_share}
"""
KNOWLEDGE="""
class PriceBelief:
    def __init__(self,good,a,b):
        assert (good,a,b)==('test-charcoal',4,8)
        self.samples=[]
    def observe_price(self,sample,rng):
        rng.random();self.samples.append(sample)
    def midpoint(self):return sum(self.samples)/len(self.samples)
    def record_sale(self,price):self.samples.append(price)
def ask_price(b,style,rng,allow_typo):
    assert style=='round' and not allow_typo and len(b.samples)==8
    return (b.midpoint(),)
"""
DUNGEONS="""
from dataclasses import dataclass
from types import SimpleNamespace
DungeonTheme=SimpleNamespace(EMBER_VAULT='ember')
DungeonDifficulty=SimpleNamespace(NORMAL='normal')
@dataclass
class Room:
    name:str
def generate_dungeon_instance(name,theme,difficulty,seed,day,actors):
    assert (name,theme,difficulty,seed,day,actors)==('test-vault','ember','normal',42,90,['99'])
    return SimpleNamespace(rooms=[Room('entry'),Room('vault')],traps=[1],chests=[1])
"""
BELIEF="""
def ensure_claim(c,key,text,authoritative_event_id):
    return c.execute('insert into claims(key,text,event) values(?,?,?)',(key,text,authoritative_event_id)).lastrowid
def add_claim_evidence(c,cid,*,evidence_kind,summary,reliability):
    return c.execute('insert into evidence(claim,kind,summary,reliability) values(?,?,?,?)',(cid,evidence_kind,summary,reliability)).lastrowid
def observe_claim(c,actor,cid,eid):
    c.execute('insert into observations values(?,?,?)',(actor,cid,eid))
    return {'accepted':True}
"""

def fixture(c):
    c.executescript("""
      create table civilian_enterprises(id integer primary key,name,location_id,cash real);
      insert into civilian_enterprises values(1,'Test charcoal workshop',15,10);
      create table commercial_stock(id integer primary key,enterprise_id,location_id,good_id,quantity real);
      insert into commercial_stock values(6,1,15,2,10);
      create table market_goods(id integer primary key,good_key);insert into market_goods values(2,'test-charcoal');
      create table offers(id integer primary key,seller,stock,qty,price,metadata);
      create table merchant_trade_contracts(id integer primary key,buyer,offer,status,amount_paid,delivered_quantity);
      create table rejected_attempts(kind);
      create table background_population_sources(id integer primary key,population_estimate);
      insert into background_population_sources values(1,100),(2,80),(3,50);
      create table migrations(id integer primary key,external_id);
      create table agriculture_fields(id integer primary key,location_id,next_harvest_day);
      insert into agriculture_fields values(1,15,300);
      create table environments(loc,climate);
      create table conditions(loc,start,end,factor,metadata);
      create table harvests(day,actual);
      create table buildings(id integer primary key,name,metadata);
      create table model_requests(id integer primary key,input_json,response,applied);
      create table config(packet_dir);
      create table calendar(day);insert into calendar values(90);
      create table political_polities(id integer primary key,stability);insert into political_polities values(1,100);
      create table processes(pid,rate);
      create table events(id integer primary key,day,kind,title,data,actor,visibility);
      create table locations(id integer primary key,name,kind,parent_location_id,notes);
      insert into locations values(15,'Town','region',null,null);
      create table claims(id integer primary key,key,text,event references events(id));
      create table evidence(id integer primary key,claim references claims(id),kind,summary,reliability);
      create table observations(actor,claim,evidence);
    """)

def write(root,path,body):
    f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)

def ns(source):
    d={};exec(source,d);return N(**{k:v for k,v in d.items() if not k.startswith('__')})

def trade_api():
    return N(merchant=ns(MERCHANT),civilian=ns(CIVILIAN))

class ExternalIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.row_factory=sqlite3.Row;self.c.execute('pragma foreign_keys=on');fixture(self.c)

    def test_trade_rejections_and_actual_conservation(self):
        c=self.c;api=trade_api()
        with c:
            c.execute('begin immediate');r=integration_trade(c,api,dict(qty=16,id='Q'))
        self.assertEqual(r['before'],r['after'])
        self.assertEqual((r['quantity'],r['paid']),(8,257))
        self.assertTrue(r['unscaled_rejected'] and r['duplicate_dispatch_rejected'])
        self.assertEqual(c.execute('select count(*) from rejected_attempts').fetchone()[0],0)
        self.assertEqual(json.loads(c.execute('select metadata from offers').fetchone()[0]),{'questless_id':'Q'})

    def test_bad_trade_and_population_roll_back(self):
        c=self.c;api=trade_api();h=digest(c)
        # A native offer that wrongly accepts the oversized contract is not a pass.
        api.merchant.create_trade_offer=lambda *a,**kw:1
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');integration_trade(c,api,dict(qty=16,id='Q'))
        self.assertEqual(digest(c),h)
        # A bad native population transfer changes total population and must roll back.
        def bad(c,*args,**kw):return c.execute('update background_population_sources set population_estimate=0 where id=1').rowcount
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');integration_history(c,N(pop=N(transfer_population=bad)),dict(id='history',deltas=dict(count=10)))
        self.assertEqual(digest(c),h)

    def test_weather_baseline_and_empty_decision(self):
        c=self.c;eco=ns(ECOLOGY)
        def resolve(c,field,day):
            actual=100*eco.production_factor(c,field['location_id'],day,'food')
            c.execute('insert into harvests values(?,?)',(day,actual));return {'actual':actual}
        r=integration_weather(c,N(ecology=eco,agriculture=N(_resolve_field=resolve)),{'type':'HAIL'})
        self.assertEqual(r,dict(baseline=100,hail=70,factor=.7,after_expiry=1))
        self.assertEqual([tuple(x) for x in c.execute('select * from harvests')],[(300,70)])
        api=N(mg=N(set_model_config=lambda *a,**kw:None,create_decision_request=lambda c,*a:{
            'request_id':c.execute('insert into model_requests(input_json) values(?)',(json.dumps({'candidate_options':[]}),)).lastrowid},
            import_response=lambda *a:self.fail('no options means no response')))
        self.assertEqual(integration_decision(c,api,'packets'),{'candidates':0})

    def test_actual_profile_subprocesses_and_failed_branch_diagnostic(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);source=p/'fixture.db';root=p/'upstream'
            with sqlite3.connect(source) as c:fixture(c)
            original=source.read_bytes()
            write(root,'engine/__init__.py','')
            write(root,'engine/db.py','import sqlite3,os\ndef connect():\n c=sqlite3.connect(os.environ["CAERNESS_DB_PATH"]);c.row_factory=sqlite3.Row;return c\n')
            for name,body in [('merchant',MERCHANT),('civilian',CIVILIAN),('background_population',POP),
                ('ecology',ECOLOGY),('agriculture',AGRICULTURE),('civilian_life',VILLAGE),('model_gateway',GATEWAY),
                ('simulation',SIMULATION),('politics',POLITICS),('belief',BELIEF)]:
                write(root,'engine/'+name+'.py',body)
            write(root,'simulation.py',AGRARIAN)
            write(root,'everfeld/__init__.py','');write(root,'everfeld/knowledge.py',KNOWLEDGE);write(root,'everfeld/dungeons.py',DUNGEONS)
            trial=p/'trial';trial.mkdir()
            for name,data in [('quest.json',dict(id='Q',qty=16)),('results.json',dict(history=dict(payload=dict(id='H',deltas=dict(count=10))))),
                              ('weather.json',dict(type='HAIL')),('village.json',dict(world=dict(seed=7),buildings=[dict(name='Hut',size=4),dict(name='Shop',size=8)]))]:
                (trial/name).write_text(json.dumps(data))
            def run(profile,dirname=None,success=True):
                out=p/(dirname or profile)
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--source',str(root),'--database',str(source),
                     '--output',str(out),'--trial-directory',str(trial)]
                r=subprocess.run(cmd,capture_output=True,text=True)
                if success:self.assertEqual(r.returncode,0,r.stderr)
                else:self.assertNotEqual(r.returncode,0)
                self.assertEqual(source.read_bytes(),original)
                return out,json.loads((out/'results.json').read_text())
            out,r=run('integration-round2')
            self.assertEqual(list(r),['trade','history','weather','village','decision'])
            self.assertEqual(r['history']['after'],[90,90])
            self.assertEqual(r['weather']['hail'],70)
            self.assertEqual(r['decision']['chosen'],'first')
            self.assertEqual(r['village']['imported'],2)
            with sqlite3.connect(out/'village.db') as c:
                self.assertEqual(json.loads(c.execute('select metadata from buildings where id=2').fetchone()[0]),
                                 dict(external_world_seed=7,external_building_index=1,original=dict(name='Shop',size=8)))
            (trial/'quest.json').write_text(json.dumps(dict(id='Q',qty=2)))
            out,r=run('integration-round2','failure',False)
            self.assertIn('error',r['trade']);self.assertEqual(r['decision']['chosen'],'first')
            with sqlite3.connect(out/'trade.db') as c:self.assertEqual(c.execute('select count(*) from civilian_enterprises').fetchone()[0],1)
            out,r=run('everfeld-market')
            self.assertEqual([x['price'] for x in r],[3,12])
            self.assertEqual([x['cash'] for x in r],[[[16],[94]],[[34],[76]]])
            for case in r:
                with sqlite3.connect(out/(case['branch']+'.db')) as c:
                    self.assertEqual(c.execute('select key,kind,reliability from claims join evidence on claims.id=evidence.claim').fetchone(),('test-vault','observation',1))
                    self.assertEqual(json.loads(c.execute('select notes from locations where id=?',(case['location'],)).fetchone()[0])['rooms'],[{'name':'entry'},{'name':'vault'}])
            out,r=run('agrarian')
            self.assertEqual([x['land'] for x in r],[240,240])
            self.assertLess(r[1]['final'],r[0]['final'])
            for case in r:
                with sqlite3.connect(out/(case['branch']+'.db')) as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],180)

# Supply
class SupplyFixture(RegionalSupplyOperations):
    """SQL fixture for reconciliation; native-engine verification is separate."""
    def __init__(self):
        self.sim = SimpleNamespace(current_day=lambda c: 12)

    def cfg(self, c):
        return {'employer': 1, 'raw_good': 12}

    def supply_cfg(self, c):
        return {'receiving': 2}

    def clock(self, c):
        return 576

    def stock(self, c, enterprise, good, quantity):
        c.execute('update commercial_stock set quantity=quantity+? where enterprise_id=? and good_id=?',
                  (quantity, enterprise, good))

    def raw_available(self, c):
        return native_stock_quantity(c,1, 12)


class SupplyMigrationTest(unittest.TestCase):
    def make_db(self, ship, trade, paid, cash, stock):
        c = sqlite3.connect(':memory:')
        self.addCleanup(c.close)
        c.row_factory = sqlite3.Row
        c.executescript("""
            create table civilian_enterprises(id integer primary key, cash real, updated_day integer);
            insert into civilian_enterprises values(1,10,10),(2,0,10);
            create table commercial_stock(enterprise_id integer, good_id integer, quantity real);
            insert into commercial_stock values(1,12,2),(2,2,0);
            create table supply_orders(contract integer, shipment integer, quantity integer,
                                       cost real, status text, allocated_tick integer);
            insert into supply_orders values(3,4,4,8,'in_transit',null);
            create table commercial_shipments(id integer, status text, arrived_day integer);
            create table merchant_trade_contracts(id integer, status text, amount_paid real);
            create table commercial_cash_transfers(day integer, from_enterprise_id integer,
                to_enterprise_id integer, amount real, transfer_kind text,
                trade_contract_id integer, metadata_json text);
            create table supply_events(tick integer, kind text, contract integer, payload text);
        """)
        c.execute('insert into commercial_shipments values (4,?,12)', (ship,))
        c.execute('insert into merchant_trade_contracts values (3,?,?)', (trade, paid))
        c.execute('update civilian_enterprises set cash=? where id=2', (cash,))
        c.execute('update commercial_stock set quantity=? where enterprise_id=2', (stock,))
        c.commit()
        return c

    def test_native_shipment_outcomes_preserve_cash_and_grain(self):
        s = SupplyFixture()
        for ship, trade, paid, cash, food, status, employer_raw, receiver_cash in [
            ('delivered', 'fulfilled', 8, 0, 4, 'allocated', 6, 0),
            ('cancelled', 'in_transit', 0, 8, 0, 'cancelled', 2, 0),
            ('lost', 'in_transit', 0, 8, 0, 'lost', 2, 0),
            ('delivered', 'breached', 0, 8, 4, 'quarantined', 2, 8),
            ('in_transit', 'in_transit', 0, 8, 0, 'in_transit', 2, 8),
        ]:
            with self.subTest(ship=ship, trade=trade):
                c = self.make_db(ship, trade, paid, cash, food)
                c.execute('begin immediate')
                before_cash = native_cash(c,1) + native_cash(c,2)
                reconcile_supply_shipments(s,c)
                self.assertEqual(val(c, 'select status from supply_orders'), status)
                self.assertEqual(s.raw_available(c), employer_raw)
                self.assertEqual(native_cash(c,2), receiver_cash)
                self.assertEqual(native_cash(c,1) + native_cash(c,2), before_cash)
                self.assertEqual(native_stock_quantity(c,2, 2), 0 if status == 'allocated' else food)
                if status in ('lost', 'cancelled'):
                    self.assertEqual(val(c, 'select status from merchant_trade_contracts'), 'cancelled')
                    transfer = c.execute('select * from commercial_cash_transfers').fetchone()
                    self.assertEqual(tuple(transfer)[:6], (12, 2, 1, 8, 'supply_reserve_return', 3))
                if status != 'in_transit':
                    self.assertEqual(val(c, 'select kind from supply_events'), status)
                else:
                    self.assertEqual(val(c, 'select count(*) from supply_events'), 0)
                before = digest(c)
                reconcile_supply_shipments(s,c)
                self.assertEqual(digest(c), before)
                c.rollback()

    def test_reject_inconsistent_paid_delivery_and_unfunded_transfer(self):
        s = SupplyFixture()
        c = self.make_db('delivered', 'fulfilled', 7, 0, 4)
        c.execute('begin immediate')
        before = digest(c)
        with self.assertRaises(AssertionError):
            reconcile_supply_shipments(s,c)
        with self.assertRaises(AssertionError):
            s.move_money(c, 1, 2, 11, 'supply_reserved')
        self.assertEqual(digest(c), before)
        c.rollback()

    def test_supply_cli_selects_layer_and_refuses_news_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'supply.db'
            with sqlite3.connect(path):
                pass
            prefix = ['--sources', directory, '--db', str(path)]
            with patch.object(information, '_SupplyScheduler') as supply, \
                 patch.object(information, 'NewsScheduler') as news:
                supply.return_value.summary_supply.return_value = {'layer': 'supply'}
                news.return_value.summary_news.return_value = {'layer': 'news'}
                for args, layer in [(['--layer', 'supply'], 'supply'), ([], 'news')]:
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        information.main(prefix + args + ['verify'])
                    self.assertEqual(json.loads(out.getvalue()), {'layer': layer})
                supply.return_value.verify_full.assert_called_once()
                news.return_value.verify_full.assert_called_once()
            with sqlite3.connect(path) as c:
                c.execute('create table news_config(id integer)')
                before = digest(c)
            for command in (['run', '--prefix', 'probe'], ['step', 'probe'],
                            ['view', '--actor', '1'], ['verify']):
                with self.subTest(command=command[0]), \
                     patch.object(information, '_SupplyScheduler') as supply:
                    with contextlib.redirect_stderr(io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as stopped:
                            information.main(prefix + ['--layer', 'supply'] + command)
                    self.assertEqual(stopped.exception.code, 2)
                    self.assertIn('supply CLI is disabled', err.getvalue())
                    supply.assert_not_called()
                    with connect(path) as c:
                        self.assertEqual(digest(c), before)

class SharedFrontierForwardingTest(unittest.TestCase):
    def test_supply_and_news_forward_shared_activity_settlement(self):
        from rpg_world.supply import SupplyScheduler
        from rpg_world.story import StoryScheduler
        c = object()
        for layer in (SupplyScheduler, information.NewsScheduler):
            for settle in (False, True):
                with self.subTest(layer=layer.__name__, settle=settle):
                    scheduler = object.__new__(layer)
                    scheduler.installed_news = lambda db: False
                    scheduler.supply_installed = lambda db: True
                    collected = []
                    with patch.object(StoryScheduler, 'advance', autospec=True) as parent, patch.object(
                            supply, 'reconcile_supply_shipments', side_effect=lambda runtime,db:collected.append(db)) as collect:
                        scheduler.advance(c, 1, sleep_actor=3, skip_actor=5, settle_actors=settle)
                        parent.assert_called_once_with(scheduler, c, 1, 3, 5, settle_actors=settle)
                        collect.assert_called_once_with(scheduler,c)
                    self.assertEqual(collected, [c])


if __name__ == "__main__":
    unittest.main()
