"""Synthetic decision, recovery and planning orchestration, not upstream medical qualification."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as N

from migration.consolidated.discovery_profiles import native_care,native_health_decision,health_replan
from rpg_world.characters import historical_health_scores
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=ROOT/'migration/consolidated/discovery_profiles.py'

HEALTH="""
import json
def build_health_packet(c,actor):
    cap,stamina=c.execute('select capacity,stamina from profiles where actor=?',(actor,)).fetchone()
    return dict(functional_capacity=cap,stamina_capacity=stamina,conditions=[
        {'label':r[0],'severity':r[1]} for r in c.execute('select label,severity from health_conditions where actor_id=?',(actor,))])
def add_treatment(c,actor,kind,*,condition_id,quality,adherence,end_day):
    assert (actor,kind,condition_id,quality,adherence,end_day)==(99,'rest',17,80,80,120)
    return c.execute('insert into treatments(actor,kind,condition_id,quality,adherence,end_day) values(?,?,?,?,?,?)',
        (actor,kind,condition_id,quality,adherence,end_day)).lastrowid
def _care_location(c,actor):
    return c.execute('select location from profiles where actor=?',(actor,)).fetchone()[0]
def create_care_site(c,key,name,*,location_id,quality,capacity_per_day,metadata):
    assert (key,name,location_id,quality,capacity_per_day)==('test:clinic','Test clinic',15,80,2)
    assert metadata=={'aggregate_provider_domains':{'medicine':80}}
    return c.execute('insert into care_sites(key,name,location,quality,capacity,metadata) values(?,?,?,?,?,?)',
        (key,name,location_id,quality,capacity_per_day,json.dumps(metadata))).lastrowid
def request_care(c,actor,cid,site_id):
    assert (actor,cid)==(99,17)
    return c.execute("insert into health_care_requests(actor_id,condition_id,site_id,status) values(?,?,?,'pending')",
                     (actor,cid,site_id)).lastrowid
"""

SIMULATION="""
def current_day(c):return c.execute('select day from calendar').fetchone()[0]
def advance_connection(c,n):
    day=current_day(c)
    assert n>=0
    c.execute('update calendar set day=day+?',(n,))
    if c.execute("select 1 from health_care_requests where status='pending'").fetchone():
        c.execute("update health_care_requests set status='treated',treated_day=?,delay_days=1",(day+1,))
        c.execute("insert into interactions(proposer_actor_id,status,interaction_type,resolution_summary) values(99,'completed','care','Treated')")
    rest=c.execute('select end_day from treatments where actor=99').fetchone()
    rate=1
    bonus=2*n if c.execute("select 1 from health_care_requests where status='treated'").fetchone() else 0
    if rest:bonus+=max(0,min(day+n,rest[0])-day)
    gain=n*rate+bonus
    c.execute('update profiles set capacity=min(capacity+?,100),stamina=min(stamina+?,100) where actor=99',(gain,gain))
    c.execute('update health_conditions set severity=max(0,severity-?) where actor_id=99',(gain,))
"""
GATEWAY="""
import json
def set_model_config(c,packet_dir):
    c.execute('insert into gateway_config values(?)',(packet_dir,))
def create_decision_request(c,actor,mode,provider):
    assert (actor,mode,provider)==(99,'ACTIVE','chatgpt')
    opts=[dict(candidate_key='rest',action_kind='hold_position',utility_hint=1),
          dict(candidate_key='request',action_kind='social_request',utility_hint=3),
          dict(candidate_key='chat-low',action_kind='talk',utility_hint=4),
          dict(candidate_key='chat-high',action_kind='talk',utility_hint=8)]
    rid=c.execute('insert into model_requests(input_json) values(?)',(json.dumps(dict(candidate_options=opts)),)).lastrowid
    return {'request_id':rid}
def import_response(c,rid,raw):
    response=json.loads(raw)
    assert response['request_id']==rid and response['task_type']=='npc_decision'
    assert response['proposal']['rationale']=='Aevum score with native utility tie break'
    c.execute('update model_requests set response=? where id=?',(raw,rid))
def apply_model_request(c,rid):
    key=json.loads(c.execute('select response from model_requests where id=?',(rid,)).fetchone()[0])['proposal']['candidate_key']
    c.execute('update model_requests set applied=? where id=?',(key,rid))
    return {'applied':key}
"""
MAXIM="""
import json
from types import SimpleNamespace as N
class NAc:
    def load(self,path,apply_decay):
        assert not apply_decay
        with open(path) as f:self.links=json.load(f)
    def get_links_for_event(self,key):
        return [N(predicted_value=self.links[key])] if key in self.links else []
"""
AEVUM="""
def score_self_directed_action(char,world,action):
    assert world['day']==90 and world['hour']==10 and char['traits']=={'rule_obedience':0}
    assert not char['recent_actions']
    if action['name'] in ('expedition','stay'):
        assert char['needs']=={'connection':57,'family_responsibility':50}
        return {'score':char['activity_preferences'][action['action_type']]}
    assert char['activity_preferences']=={}
    return {'score':sum(char['needs'].get(k,0)*v/100 for k,v in action['satisfies'].items())}
"""
POPSIM_PEOPLE="""
def new_person(actor):
    assert actor=='645'
    return dict(condition={},preferences={},competencies={'recipes':{}},routine={})
def goal(actor,variable,kind,lo,hi):
    assert (actor,variable,kind,lo,hi)==('645','nourishment','pressure',30,70)
    return dict(actor=actor,variable=variable)
"""
POPSIM_PLANNING="""
class PerceivedState:
    def __init__(self,actor,tick,condition,facts,goals,preferences,recipes,depth,routine,promise):
        assert (actor,tick,depth,promise)==('645',0,3,{'due':32,'fulfilled':True})
        assert condition['nourishment']==35 and condition['rest']==100
        assert facts['cash']['value']==16
        assert facts['route:shop']['value']=={'from':'home','to':'bakery','metres':1000,'open':True}
        assert all(x['tick']==0 and x['source']=='fixture' and x['confidence']==1 for x in facts.values())
        assert len(goals)==1
        self.condition=condition;self.facts=facts
class BoundedPlanner:
    def choose(self,view):
        return {'selected':{'steps':[{'recipe':'buy' if view.facts['shop_stock']['value'] else 'wait'}]},
                'projected_health':view.condition['health']}
"""

def fixture(c,injured=True):
    c.executescript("""
        create table calendar(day);insert into calendar values(90);
        create table profiles(actor integer primary key,capacity,stamina,location);
        create table health_conditions(id integer primary key,actor_id,label,severity);
        create table treatments(id integer primary key,actor,kind,condition_id,quality,adherence,end_day);
        create table care_sites(id integer primary key,key,name,location,quality,capacity,metadata);
        create table health_care_requests(id integer primary key,actor_id,condition_id,site_id,status,treated_day,delay_days);
        create table interactions(id integer primary key,proposer_actor_id,status,interaction_type,resolution_summary);
        create table gateway_config(packet_dir);
        create table model_requests(id integer primary key,input_json,response,applied);
    """)
    for actor in (99,645):
        c.execute('insert into profiles values(?,?,?,15)',(actor,60 if injured else 100,10 if injured else 100))
    if injured:c.execute("insert into health_conditions values(17,99,'Expedition injury',80)")
    c.commit()

def ns(source):
    scope={};exec(source,scope)
    return N(**{k:v for k,v in scope.items() if not k.startswith('__')})

def write(root,name,body):
    path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(body)

class NativeHealthProfiles(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:');self.addCleanup(self.c.close);self.c.row_factory=sqlite3.Row
        self.c.execute('pragma foreign_keys=on');fixture(self.c)

    def test_health_only_scoring_ties_and_memory_independence(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),mg=ns(GATEWAY),score_self_directed_action=ns(AEVUM).score_self_directed_action)
        rows=[]
        for value in (.1,.9):
            self.c.execute('begin immediate')
            n=N(get_links_for_event=lambda k:[N(predicted_value=value)])
            r=native_health_decision(self.c,'injury',api,n,'packets')
            self.assertEqual(r['choice']['key'],'rest')
            self.assertEqual(r['memory'],value)
            rows.append(r);self.c.rollback()
        self.assertEqual(rows[0]['scores'],rows[1]['scores'])
        self.c.execute('update profiles set capacity=100,stamina=100')
        r=native_health_decision(self.c,'success',api,n,'packets')
        self.assertEqual(r['choice']['key'],'chat-high')
        self.assertEqual(r['result'],{'applied':'chat-high'})
        self.assertEqual(self.c.execute('select day from calendar').fetchone()[0],90)

    def test_missing_candidate_rolls_back(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),mg=ns(GATEWAY),score_self_directed_action=ns(AEVUM).score_self_directed_action)
        api.mg.create_decision_request=lambda c,*a:{'request_id':c.execute('insert into model_requests(input_json) values(?)',('{"candidate_options":[]}',)).lastrowid}
        before=digest(self.c)
        with self.assertRaises(AssertionError),self.c:
            self.c.execute('begin immediate');native_health_decision(self.c,'injury',api,N(get_links_for_event=lambda k:[N(predicted_value=.5)]),'packets')
        self.assertEqual(digest(self.c),before)

    def test_care_missing_condition_or_clock_rollback(self):
        c=self.c;h=ns(HEALTH);sim=ns(SIMULATION);baseline=digest(c)
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');c.execute('delete from health_conditions');native_care(c,'clinic',h,sim)
        self.assertEqual(digest(c),baseline)
        sim.advance_connection=lambda c,n:c.execute('update calendar set day=day+?',(n+1,))
        with self.assertRaises(AssertionError),c:
            c.execute('begin immediate');native_care(c,'rest',h,sim)
        self.assertEqual(digest(c),baseline)

    def test_planner_read_only_and_fixture_inputs(self):
        api=N(health=ns(HEALTH),simulation=ns(SIMULATION),score_self_directed_action=ns(AEVUM).score_self_directed_action,
              PerceivedState=ns(POPSIM_PLANNING).PerceivedState,BoundedPlanner=ns(POPSIM_PLANNING).BoundedPlanner,
              new_person=ns(POPSIM_PEOPLE).new_person,goal=ns(POPSIM_PEOPLE).goal)
        n=N(get_links_for_event=lambda key:[N(predicted_value=.9)])
        h=digest(self.c);self.c.execute('pragma query_only=on')
        rows=health_replan(self.c,'injured',api,n)
        self.assertEqual(digest(self.c),h)
        self.assertEqual([r['stock'] for r in rows],[0,20])
        self.assertEqual([r['plan']['selected']['steps'][0]['recipe'] for r in rows],['wait','buy'])
        self.assertEqual([r['plan']['projected_health'] for r in rows],[60,60])

    def test_actual_cli_branches_restored_memory_and_source_preservation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/'sources';source=p/'historical';source.mkdir()
            write(root,'engine/__init__.py','')
            write(root,'engine/db.py','import sqlite3,os\ndef connect():\n c=sqlite3.connect(os.environ["CAERNESS_DB_PATH"]);c.row_factory=sqlite3.Row;return c\n')
            for name,body in [('health',HEALTH),('simulation',SIMULATION),('model_gateway',GATEWAY)]:
                write(root,'engine/'+name+'.py',body)
            write(root,'maxim/decisions/nac.py',MAXIM)
            write(root,'aevum/character/decision.py',AEVUM)
            write(root,'popsim/planning.py',POPSIM_PLANNING);write(root,'popsim/people.py',POPSIM_PEOPLE)
            inputs={}
            for branch,injured in [('success',False),('injury',True),('control',False),('injured',True)]:
                f=source/(branch+'.db')
                with sqlite3.connect(f) as c:fixture(c,injured)
                inputs[f]=f.read_bytes()
                if branch in ('success','injury'):
                    m=source/(branch+'.memory.json');m.write_text(json.dumps({'experiment':.2 if injured else .9}));inputs[m]=m.read_bytes()
            m=source/'team-645.json';m.write_text(json.dumps({'cooperate:140':.8}));inputs[m]=m.read_bytes()
            def run(profile,database,extra=()):
                out=p/profile
                cmd=[sys.executable,str(CANDIDATE),'--profile',profile,'--source',str(root),
                     '--database',str(database),'--output',str(out),*extra]
                r=subprocess.run(cmd,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertTrue(all(f.read_bytes()==before for f,before in inputs.items()))
                return out,json.loads((out/('care.json' if profile=='native-care' else 'results.json')).read_text())
            out,rows=run('native-health-decision',source)
            self.assertEqual([r['choice']['key'] for r in rows],['chat-high','rest'])
            self.assertEqual([r['memory'] for r in rows],[.9,.2])
            care,rows=run('native-care',source/'injury.db')
            self.assertEqual([r['branch'] for r in rows],['control','rest','clinic'])
            for r in rows:
                self.assertEqual([x['offset'] for x in r['timeline']],[14,30,60])
                with sqlite3.connect(care/(r['branch']+'-care.db')) as c:
                    self.assertEqual(c.execute('select day from calendar').fetchone()[0],150)
                    self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(rows[0]['timeline'][0]['requests'],[])
            self.assertEqual(rows[2]['timeline'][0]['requests'],[dict(status='treated',treated_day=91,delay_days=1)])
            self.assertGreater(rows[2]['timeline'][0]['health']['functional_capacity'],rows[0]['timeline'][0]['health']['functional_capacity'])
            out,rows=run('health-replan',source,['--memory',str(m)])
            self.assertEqual([r['branch'] for r in rows],['control','control','injured','injured'])
            self.assertEqual([r['choice'] for r in rows],['expedition','expedition','stay','stay'])
            self.assertEqual([r['plan']['projected_health'] for r in rows],[100,100,60,60])
            for branch in ('control','injured'):
                with sqlite3.connect(out/(branch+'.db')) as c,sqlite3.connect(source/(branch+'.db')) as base:
                    self.assertEqual(digest(c),digest(base))
