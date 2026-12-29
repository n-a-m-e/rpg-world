"""Synthetic native-shaped checks for entitlement/legal and material ageing profiles."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from migration.consolidated.discovery_profiles import provenance_case,aging_input,AGE_YEARS,YEAR_SECONDS
from rpg_world.economy import advance_material_aging,material_aging_checkpoint,persist_material_aging
from rpg_world.upstream import material_aging_worker
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'migration/consolidated/discovery_profiles.py'

GENESIS="""
import json
from pathlib import Path
from types import SimpleNamespace
class MaterialAgingRegistry:
    def __init__(self):self.items={};self.practices={};self.tick_count=0;self.time=0
    def spawn(self,id,material,owner,time,exposure):
        assert type(id)==int and time==0
        self.items[id]=dict(material=material,owner=owner,exposure=exposure,integrity=1)
        return SimpleNamespace(instance_id=id)
    def instance(self,id):
        assert type(id)==int
        return SimpleNamespace(**self.items[id])
    def teach_practice(self,owner,practice):self.practices[str(owner)]=practice
    def tick(self,time):
        assert time>=self.time
        self.time=time;self.tick_count+=1
        year=time/(365*86400)
        for item in self.items.values():
            rate=.03 if self.practices.get(str(item['owner']))=='oiling' else .05
            if item['exposure']=='salt_water':rate=.20
            elif item['material']=='wood_oak':rate=.08
            elif item['material']=='alloy_Cu70Sn30':rate=.015
            item['integrity']=max(0,1-year*rate)
def save_aging_state(sim,folder):
    r=sim._aging_registry
    Path(folder,'aging.json').write_text(json.dumps(dict(items=r.items,practices=r.practices,time=r.time,tick_count=r.tick_count),sort_keys=True))
    return True
def load_aging_state(sim,folder):
    raw=json.loads(Path(folder,'aging.json').read_text())
    r=sim._aging_registry
    r.items={int(k):v for k,v in raw['items'].items()}
    r.practices=raw['practices'];r.time=raw['time'];r.tick_count=raw['tick_count']
    return True
"""

BAKERRRR="""
def stamp_item_provenance(sim,item,source_context):
    assert sim is None
    return {'context':source_context}
def item_entitlement_for_actor(sim,actor,item):
    assert actor==140
    return {'owner':item['owner_eid'],'context':item['metadata']['context'],
            'latent_claim_violation':item['owner_eid'] is not None and item['owner_eid']!=actor,
            'owner_tag':item['owner_tag']}
"""

CIVILIAN="""
def create_enterprise(c,name,kind,location_id,cash,owner_actor_id):
    assert (kind,location_id,cash)==('merchant_house',15,100)
    return c.execute('insert into civilian_enterprises(name,cash,owner) values(?,?,?)',(name,cash,owner_actor_id)).lastrowid
"""

LAW="""
import json
def create_jurisdiction(c,key,name,scope,location_id,priority):
    assert (key,name,scope,location_id,priority)==('test-provenance','Test jurisdiction','local',15,100)
    return c.execute('insert into jurisdictions(key) values(?)',(key,)).lastrowid
def add_rule(c,j,key,name,kind,evidence_threshold,default_remedy):
    assert (key,name,kind,default_remedy)==('test-property','Property claim','property','restitution')
    c.execute('insert into rules values(?,?)',(j,evidence_threshold))
def create_office(c,key,name,j,location_id,capacity,integrity,corruption_pressure):
    assert (key,name,location_id,capacity,integrity,corruption_pressure)==('test-office','Test office',15,100,70,0)
    c.execute('insert into offices values(?,?)',(key,j))
def file_case(c,location_id,matter_kind,claim_text,claimant_enterprise_id,respondent_enterprise_id,amount_claimed):
    assert (location_id,matter_kind,claim_text,amount_claimed)==(15,'property','Disputed item fixture',20)
    return c.execute('insert into law_cases(claimant,respondent,amount,status) values(?,?,?,?)',
                     (claimant_enterprise_id,respondent_enterprise_id,amount_claimed,'filed')).lastrowid
def add_case_evidence(c,case,kind,summary,strength,metadata):
    assert (kind,summary)==('provenance','Item entitlement assessment')
    c.execute('insert into law_evidence values(?,?,?)',(case,strength,json.dumps(metadata,sort_keys=True)))
"""

SIMULATION="""
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def advance_connection(c,n):
    c.execute('update calendar set day=day+?',(n,))
    for case,a,b,amount,strength in c.execute('select law_cases.id,claimant,respondent,amount,strength from law_cases join law_evidence on law_cases.id=law_evidence.case_id').fetchall():
        if strength>=c.execute('select threshold from rules').fetchone()[0]:
            c.execute('update civilian_enterprises set cash=cash+? where id=?',(amount,a))
            c.execute('update civilian_enterprises set cash=cash-? where id=?',(amount,b))
            remedy='restitution'
        else:remedy='dismissed'
        c.execute('insert into law_judgments(case_id,remedy) values(?,?)',(case,remedy))
        c.execute("update law_cases set status='decided' where id=?",(case,))
"""

OPPORTUNITY="""
import json
def register_asset(c,kind,name,owner_actor_id,location_id,quality,public_visibility,offered_for_sale,metadata):
    assert (kind,owner_actor_id,location_id,quality,public_visibility,offered_for_sale)==('test_equipment',99,15,100,100,True)
    return c.execute('insert into strategic_assets(kind,name,quality,metadata) values(?,?,?,?)',(kind,name,quality,json.dumps(metadata))).lastrowid
def create_search(c,actor,kind,target,min_quality):
    assert (actor,kind,target,min_quality)==(140,'asset','test_equipment',80)
    return c.execute('insert into searches(kind,min_quality) values(?,?)',(target,min_quality)).lastrowid
def discover_search(c,search):
    return [dict(name=r[0]) for r in c.execute('select name from strategic_assets where kind=(select kind from searches where id=?) and quality>=(select min_quality from searches where id=?) order by id',(search,search))]
"""

def ns(source):
    scope={};exec(source,scope);return N(**{k:v for k,v in scope.items() if not k.startswith('__')})

def fixture(c):
    c.executescript("""
        create table calendar(day integer);insert into calendar values(90);
        create table strategic_assets(id integer primary key,kind text,name text,quality real,metadata text);
        insert into strategic_assets values(20,'other','Existing asset',100,'{}');
        create table searches(id integer primary key,kind,min_quality);
        create table civilian_enterprises(id integer primary key,name,cash,owner);
        create table jurisdictions(id integer primary key,key);
        create table rules(j,threshold);
        create table offices(key,j);
        create table law_cases(id integer primary key,claimant,respondent,amount,status);
        create table law_evidence(case_id,strength,metadata);
        create table law_judgments(case_id,remedy);
    """)

def write(root,name,data):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data)

def local_worker(mode,value):
    g=ns(GENESIS)
    return material_aging_worker(value,g.MaterialAgingRegistry,g.save_aging_state,g.load_aging_state,
                                 sequence=mode=='material_aging_sequence')

class AgingTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close)
        self.c.execute('pragma foreign_keys=on');fixture(self.c)

    def test_native_sequence_and_reload_exact_saved_payload(self):
        args=aging_input();times=[y*YEAR_SECONDS for y in AGE_YEARS]
        expected=local_worker('material_aging_sequence',dict(args,times=times))
        first=local_worker('material_aging',dict(args,time=times[0]))
        self.assertEqual(first,expected[0])
        second=local_worker('material_aging',dict(state=first['state'],instances=list(first['spawned'].values()),time=times[1]))
        self.assertEqual(second,expected[1])
        third=local_worker('material_aging',dict(state=second['state'],instances=list(first['spawned'].values()),time=times[2]))
        self.assertEqual(third,expected[2])
        inspected=local_worker('material_aging',dict(state=third['state'],instances=list(first['spawned'].values()),inspect=True))
        self.assertEqual(inspected,third)
        self.assertLess(third['quality']['3'],80)
        self.assertGreater(third['quality']['2'],third['quality']['1'])

    def test_transactional_native_id_mapping_and_rejection(self):
        c=self.c
        with c:
            c.execute('begin immediate')
            spawn=[dict(id=20,material='alloy_Fe98C2',owner=1,time=0,exposure='humid_air')]
            advance_material_aging(c,local_worker,YEAR_SECONDS,spawn)
            state,time,mapping=material_aging_checkpoint(c)
            self.assertEqual((time,mapping),(YEAR_SECONDS,{20:20}))
        baseline=digest(c)
        with self.assertRaises(ValueError),c:
            c.execute('begin immediate');advance_material_aging(c,local_worker,0)
        self.assertEqual(digest(c),baseline)
        for result in [dict(state=state,quality={},spawned={}),
                       dict(state=state,quality={'20':101},spawned={}),
                       dict(state=state,quality={'20':float('nan')},spawned={}),
                       dict(state={},quality={'20':90},spawned={})]:
            with self.assertRaises(AssertionError),c:
                c.execute('begin immediate');persist_material_aging(c,result,YEAR_SECONDS)
            self.assertEqual(digest(c),baseline)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');c.execute("update material_aging_state set sha256='incorrect'")
            advance_material_aging(c,local_worker,2*YEAR_SECONDS)
        self.assertEqual(digest(c),baseline)
        with c:
            c.execute('begin immediate');advance_material_aging(c,local_worker,2*YEAR_SECONDS)
            self.assertEqual(material_aging_checkpoint(c)[2],{20:20})
        self.assertAlmostEqual(c.execute('select quality from strategic_assets where id=20').fetchone()[0],90)

    def test_legacy_mapping_schema_is_preserved(self):
        c=self.c
        c.execute('create table material_aging_assets(asset integer primary key references strategic_assets(id),instance text not null)')
        c.commit()
        with c:
            c.execute('begin immediate')
            self.assertEqual(material_aging_checkpoint(c),({},None,{}))
            self.assertIn('native_instance',{r[1] for r in c.execute('pragma table_info(material_aging_assets)')})

class ProvenanceTests(unittest.TestCase):
    def test_missing_judgment_rollback(self):
        c=sqlite3.connect(':memory:');self.addCleanup(c.close);fixture(c);c.row_factory=sqlite3.Row
        sim=ns(SIMULATION)
        sim.advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n,))
        baseline=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');provenance_case(c,'private',{'latent_claim_violation':True},ns(LAW),ns(CIVILIAN),sim)
        self.assertEqual(digest(c),baseline)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');provenance_case(c,'private',{'latent_claim_violation':'yes'},ns(LAW),ns(CIVILIAN),sim)
        self.assertEqual(digest(c),baseline)

    def test_real_cli_profiles_with_conflicting_engine_names(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);caerness=p/'caerness';specialists=p/'specialists'
            write(caerness,'engine/__init__.py','')
            write(caerness,'engine/db.py',"""import os,sqlite3
def connect():
    c=sqlite3.connect(os.environ['CAERNESS_DB_PATH']);c.row_factory=sqlite3.Row;return c
""")
            for name,source in [('law',LAW),('civilian',CIVILIAN),('simulation',SIMULATION),('opportunity',OPPORTUNITY)]:
                write(caerness,'engine/'+name+'.py',source)
            write(specialists,'genesis-engine-fixture/runtime/engine/__init__.py','')
            write(specialists,'genesis-engine-fixture/runtime/engine/material_aging.py',GENESIS)
            write(specialists,'bakerrrr-fixture/game/__init__.py','')
            write(specialists,'bakerrrr-fixture/game/system_support/item_provenance_runtime.py',BAKERRRR)
            write(specialists,'bakerrrr-fixture/engine/__init__.py','raise AssertionError("wrong engine namespace")')
            source=p/'source.db'
            with sqlite3.connect(source) as c:fixture(c)
            before=source.read_bytes()
            def run(profile,extra=()):
                out=p/profile
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--database',str(source),'--output',str(out),
                     '--source',str(caerness),'--source-root',str(specialists),*extra]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(source.read_bytes(),before)
                return out,json.loads((out/'results.json').read_text())
            out,cases=run('provenance')
            self.assertEqual([r['branch'] for r in cases],['private','salvage','own'])
            self.assertEqual([r['judgment']['remedy'] for r in cases],['restitution','dismissed','dismissed'])
            self.assertEqual([r['cash'] for r in cases],[[120,80],[100,100],[100,100]])
            for case in cases:
                with sqlite3.connect(out/(case['branch']+'.db')) as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],130)
                    self.assertEqual(c.execute('select strength from law_evidence').fetchone()[0],100 if case['branch']=='private' else 25)
            out,result=run('asset-aging')
            self.assertTrue(all(result[k] for k in ('equal','state_equal','database_equal')))
            rows=result['continuous']['rows']
            self.assertEqual([r['year'] for r in rows],[1,2,5])
            self.assertNotIn('coastal iron',rows[-1]['eligible'])
            self.assertIn('oiled iron',rows[-1]['eligible'])
            for branch in ('continuous','restored'):
                with sqlite3.connect(out/branch/'world.db') as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],90)
                    self.assertEqual(c.execute('select quality from strategic_assets where id=20').fetchone()[0],100)
                    self.assertEqual(c.execute('select world_time from material_aging_state').fetchone()[0],5*YEAR_SECONDS)
                    self.assertEqual(c.execute('select asset,native_instance from material_aging_assets order by asset').fetchall(),[(i+20,str(i)) for i in range(1,6)])
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
