"""Synthetic native-shaped integration tests, not pinned-upstream qualification."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from migration.consolidated.economic_feedback import (integration_trade,integration_history,
    integration_weather,integration_decision,everfeld_market,agrarian_projection)
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'migration/consolidated/economic_feedback.py'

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
