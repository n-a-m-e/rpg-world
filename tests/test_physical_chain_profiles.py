import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace as N

from migration.consolidated.spatial_registry import spatial,access_worker,access_chain,navigation_chain
from migration.consolidated.movement_profiles import physical_expedition
from rpg_world.state import digest

ROOT=Path(__file__).resolve().parents[1]
Event=namedtuple('Event','day kind title description source_actor_id location_id visibility')


def layout():
    return dict(width=24,height=2,entry_x=0,entry_y=0,tiles=[[8]*24 for _ in range(2)],
                rooms=[dict(x=i*2,y=0,w=2,h=2,room_type='common_room' if i<2 else 'private')
                       for i in range(12)])


def db_fixture(c):
    c.executescript("""
        create table locations(id integer primary key,name text,kind text,
          parent_location_id integer references locations(id),notes text);
        insert into locations values(15,'Parent','region',null,null);
        create table events(id integer primary key,day integer,kind text,title text,description text,
                            actor integer,location integer references locations(id),visibility text);
        create table clock(day integer);
        insert into clock values(9);
    """)


def log(c,event):
    return c.execute('insert into events(day,kind,title,description,actor,location,visibility) values(?,?,?,?,?,?,?)',event).lastrowid


def current_day(c):
    return c.execute('select day from clock').fetchone()[0]


simulation=N(SimEvent=Event,log_event=log,current_day=current_day)


@dataclass
class Assessment:
    permitted: bool


def assess(sim,actor,prop,x,y,z):
    assert prop['metadata']['access_controller_hours']==[14,2]
    assert prop['metadata']['footprint']==dict(left=0,top=0,right=23,bottom=1)
    room=sim.structure_at(x,y,z)
    assert room['building_id']=='tavern' and room['floor']==0
    return Assessment(actor==99 or (sim.world_traits['clock']['start_hour']==16 and room['room_kind']=='common_room'))


def astar(cost,start,goal):
    # Independent simple grid fixture, not the actual Brileta implementation.
    x,y=start;out=[]
    while x!=goal[0]:
        x+=1 if goal[0]>x else -1
        if not cost[x,y]:return []
        out.append((x,y))
    while y!=goal[1]:
        y+=1 if goal[1]>y else -1
        if not cost[x,y]:return []
        out.append((x,y))
    return out


def temp_module(root,name,body):
    f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(body)


class PhysicalChainTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('pragma foreign_keys=on')
        db_fixture(self.c)

    def generators(self):
        calls=[]
        def dungeon(*args):
            calls.append(args);return N(floors=[N(rooms=[1]),N(rooms=[2,3])])
        def interior(*args,**kw):
            calls.append((args,kw));return N(**layout())
        return calls,dungeon,interior

    def test_spatial_and_access_navigation_handoff(self):
        calls,dungeon,interior=self.generators()
        spots=spatial(self.c,dungeon,interior)
        self.assertEqual([r['rooms'] for r in spots['sites']],[12,12,12,3])
        self.assertEqual(calls[-2:],[(10,20,42)]*2)
        self.assertEqual(calls[0],(('house','house'),dict(seed=42,num_residents=6)))
        worker=lambda raw:access_worker(json.loads(raw),assess,object)
        report=access_chain(self.c,worker,simulation)
        self.assertEqual(len(report['rows']),48)
        result=navigation_chain(self.c,report,astar,simulation)
        self.assertEqual(result['start'],(0,0))
        for h,a,expected in [(16,99,12),(8,99,12),(16,140,2),(8,140,0)]:
            rows=[r for r in result['rows'] if r['hour']==h and r['actor']==a]
            self.assertEqual(sum(r['reachable'] for r in rows),expected)
        events=self.c.execute('select kind,location,visibility,count(*) from events group by kind,location,visibility').fetchall()
        self.assertEqual(events,[('navigation_plan',report['location'],'private',48),
                                 ('property_access_assessment',report['location'],'private',48)])
        self.assertTrue(all(r['repeat'] and r['roundtrip'] for r in spots['sites']))

    def test_malformed_and_nondeterministic_rejected(self):
        _,dungeon,interior=self.generators();spatial(self.c,dungeon,interior);self.c.commit()
        h=digest(self.c)
        with self.assertRaises(AssertionError),self.c:
            access_chain(self.c,lambda raw:[],simulation)
        self.assertEqual(digest(self.c),h)
        calls=[]
        def unstable(raw):
            rows=access_worker(json.loads(raw),assess,object)
            calls.append(1);rows[0]['permitted']=len(calls)==1
            return rows
        with self.assertRaises(AssertionError),self.c:
            access_chain(self.c,unstable,simulation)
        self.assertEqual(digest(self.c),h)
        report=access_chain(self.c,lambda raw:access_worker(json.loads(raw),assess,object),simulation)
        self.c.commit();h=digest(self.c)
        report['rows'][0]['permitted']=False
        with self.assertRaises(AssertionError),self.c:
            navigation_chain(self.c,report,astar,simulation)
        self.assertEqual(digest(self.c),h)
        with self.assertRaises(AssertionError),self.c:
            self.c.execute('update locations set notes=notes||? where name=?',(' ','Test spatial tavern'))
            navigation_chain(self.c,None,astar,simulation)
        self.assertEqual(digest(self.c),h)
        self.assertEqual(len(navigation_chain(self.c,None,astar,simulation)['rows']),48)

    def test_actual_isolated_worker_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            temp_module(p,'game/__init__.py','')
            temp_module(p,'engine/__init__.py','')
            temp_module(p,'engine/ecs.py','class ECS: pass\n')
            temp_module(p,'game/property_access.py',"""from dataclasses import dataclass
@dataclass
class Result:
    permitted: bool
def evaluate_property_access(sim,actor,prop,*,x,y,z):
    assert sim.structure_at(x,y,z)['building_id']=='tavern'
    return Result(actor==99 or sim.world_traits['clock']['start_hour']==16)
""")
            cmd=[sys.executable,str(ROOT/'migration/consolidated/spatial_registry.py'),'access-worker','--bakerrrr',str(p)]
            first=subprocess.check_output(cmd,input=json.dumps(layout()),text=True)
            self.assertEqual(first,subprocess.check_output(cmd,input=json.dumps(layout()),text=True))
            self.assertEqual(len(json.loads(first)),48)


class ExpeditionTests(unittest.TestCase):
    def setup_world(self,arrival_day=None):
        c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row;self.addCleanup(c.close)
        c.executescript("""
          create table locations(id integer primary key,name text);
          insert into locations values(5,'Destination'),(51,'Origin');
          create table actors(id integer primary key,name text,current_location_id integer references locations(id),status text);
          insert into actors values(140,'A',51,'active'),(645,'B',51,'active');
          create table travel_plans(id integer primary key,subject_id integer,status text,current_location_id integer);
          create table clock(day integer);insert into clock values(9);
        """)
        meta=[]
        def start(c,kind,actor,target,metadata):
            self.assertEqual((kind,target),('actor',5));meta.append(metadata)
            return c.execute("insert into travel_plans(subject_id,status,current_location_id) values(?,'traveling',51)",(actor,)).lastrowid
        def advance(c,n):
            c.execute('update clock set day=day+?',(n,))
            if arrival_day is not None and current_day(c)>=arrival_day:
                c.execute("update travel_plans set status='arrived',current_location_id=5")
                c.execute('update actors set current_location_id=5 where id in (select subject_id from travel_plans)')
        calls=[]
        def context(state,actor,seed):
            self.assertEqual(seed,5)
            return actor,seed
        def evaluate(state,check,ctx):
            calls.append((state,check,ctx))
            return dict(roll=18,degree='success')
        return c,N(current_day=current_day,advance_connection=advance),N(find_route_path=lambda *a:[1],start_travel=start),evaluate,context,calls,meta

    def test_arrival_triggers_complementary_checks(self):
        c,sim,eco,ev,ctx,calls,meta=self.setup_world(11)
        result=physical_expedition(c,[140,645],sim,eco,ev,ctx)
        self.assertEqual(result['arrivals'],{140:11,645:11})
        self.assertEqual([x['actor'] for x in result['checks'].values()],[140,645])
        self.assertEqual([x[1]['roll']['equation'] for x in calls],['1d20+8','1d20+8'])
        self.assertTrue(all(set(x[0]['entities'])=={'140','645'} for x in calls))
        self.assertEqual(meta,[dict(experiment='expedition',invitation=119)]*2)
        self.assertEqual(len(result['trace']),2)

    def test_solo_and_timeout_and_no_route(self):
        c,sim,eco,ev,ctx,calls,meta=self.setup_world(10)
        result=physical_expedition(c,[140],sim,eco,ev,ctx)
        self.assertEqual([x[1]['roll']['equation'] for x in calls],['1d20+8','1d20+0'])
        self.assertTrue(all(set(x[0]['entities'])=={'140'} for x in calls))
        self.assertEqual([x['current_location_id'] for x in result['positions']],[5,51])
        c,sim,eco,ev,ctx,calls,meta=self.setup_world()
        result=physical_expedition(c,[140],sim,eco,ev,ctx)
        self.assertEqual((result['end'],len(result['trace']),result['checks'],calls),(69,60,{},[]))
        eco.find_route_path=lambda *args:[]
        with self.assertRaises(AssertionError):physical_expedition(c,[140],sim,eco,ev,ctx)

    def test_claimed_arrival_without_authoritative_position_rejected(self):
        c,sim,eco,ev,ctx,calls,meta=self.setup_world()
        def fake(c,n):
            c.execute('update clock set day=day+1')
            c.execute("update travel_plans set status='arrived',current_location_id=5")
        sim.advance_connection=fake
        h=digest(c)
        with self.assertRaises(AssertionError),c:
            physical_expedition(c,[140],sim,eco,ev,ctx)
        self.assertEqual(digest(c),h)
        self.assertEqual(calls,[])
