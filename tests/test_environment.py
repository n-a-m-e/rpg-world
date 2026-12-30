"""Routine environment verification."""
from tests.scenarios import scenario_command
import json, sqlite3, unittest
from tests.scenarios.movement import access, execute, rooms
import tempfile
from pathlib import Path
import uuid, random
from types import SimpleNamespace as N
from tests.scenarios.knowledge import derive_received, derive_interior, apply_received
from rpg_world.state import sha, digest
from contextlib import closing
from types import SimpleNamespace
from tests.scenarios.movement import explore
import numpy as np
from rpg_world.environment import navigation_mask, public_room_mask
import subprocess
import sys
from collections import namedtuple
from dataclasses import dataclass
from tests.scenarios.movement import spatial,access_worker,access_chain,navigation_chain
from tests.scenarios.movement import physical_expedition
from tests.scenarios.movement import apply, layout_mask
from tests.scenarios.movement import objects

# Access projection
class AccessProjectionTests(unittest.TestCase):
    def test_policy_and_rollback(self):
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
        c.executescript('create table locations(id integer primary key,parent_location_id integer,notes text); create table actors(id integer primary key,current_location_id integer); insert into actors values(142,5),(645,5); create table explore_clock(id integer primary key check(id=1),tick integer not null); insert into explore_clock values(1,29);')
        l=dict(width=30,height=30,tiles=[[8]*30 for _ in range(30)],rooms=[dict(x=24,y=20,w=1,h=1,connected_to=[],room_type='kitchen')])
        c.execute('insert into locations values(134,5,?)',(json.dumps(l),)); c.commit()
        execute(c,'rooms',rooms)
        def worker(p):
            self.assertEqual(p['hour'],14)
            return [dict(actor=a,room=0,permitted=a==p['prop']['owner_eid']) for a in p['actors']]
        project=lambda c:access(c,lambda mask,start,end:[end],worker)
        v=execute(c,'access',project)
        self.assertEqual(v['paths']['142']['kitchen'],[])
        self.assertEqual(v['paths']['645']['common'],[[19,20]])
        self.assertEqual(project(c),v)
        c.execute("update integration_rooms set layout_hash='bad'")
        with self.assertRaises(AssertionError): project(c)

# Environment
class EnvironmentTest(unittest.TestCase):
    def test_sqlite_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'probe.sqlite'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE probe (id INTEGER PRIMARY KEY)')
                db.execute('INSERT INTO probe VALUES (1)')
            db.close()
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                self.assertEqual(db.execute('SELECT id FROM probe').fetchall(), [(1,)])
            db.close()


class ExplorationMigrationTest(unittest.TestCase):
    def test_legacy_clock_and_midnight_rejected(self):
        from rpg_world.environment import Loop
        from rpg_world.state import digest
        loop = Loop.__new__(Loop)
        with sqlite3.connect(':memory:') as c:
            c.execute('create table integration_clock(tick integer)')
            before = digest(c)
            with self.assertRaisesRegex(ValueError, 'shared-clock migration'):
                loop.init(c)
            self.assertEqual(digest(c), before)
            c.execute('create table explore_clock(tick integer)')
            c.execute('insert into explore_clock values (47)')
            before = digest(c)
            with self.assertRaisesRegex(ValueError, 'Day boundary'):
                loop.advance(c, 1)
            self.assertEqual(digest(c), before)

    def test_layout_integrity_and_receipt_idempotence(self):
        from rpg_world.environment import Loop
        from rpg_world.state import digest, dump, sha
        loop = Loop.__new__(Loop)
        with sqlite3.connect(':memory:') as c:
            c.executescript('''
                create table locations(id integer primary key, notes text);
                create table explore_sites(site integer primary key, layout_hash text);
                create table explore_runs(id text primary key, request text, result text);
            ''')
            layout = {'rooms': [{'x': 2, 'y': 3, 'w': 4, 'h': 5}]}
            c.execute('insert into locations values (?,?)', (3, dump(layout)))
            c.execute('insert into explore_sites values (?,?)', (3, sha(dump(layout))))
            self.assertEqual(loop.layout(c, 3), layout)
            c.execute("update locations set notes='{}' where id=3")
            with self.assertRaisesRegex(ValueError, 'World layout changed'):
                loop.layout(c, 3)
            request = dict(source=1, recipient=2, site=3, skill=100, dc=1,
                           target=0, close=False, rest=False)
            result = {'status': 'confirmed'}
            c.execute('insert into explore_runs values (?,?,?)', ('one', dump(request), dump(result)))
            before = digest(c)
            # The earliest exploration loop omitted the defer argument.
            # Its historical receipt remains reusable with the default (or
            # explicit false), while a deferred objective is a distinct request.
            self.assertEqual(loop.run(c, 'one', 1, 2, 3), result)
            self.assertEqual(loop.run(c, 'one', 1, 2, 3, defer=False), result)
            with self.assertRaisesRegex(ValueError, 'different parameters'):
                loop.run(c, 'one', 1, 2, 3, dc=2)
            with self.assertRaisesRegex(ValueError, 'different parameters'):
                loop.run(c, 'one', 1, 2, 3, defer=True)
            self.assertEqual(digest(c), before)
            deferred = {'status': 'objective_created'}
            c.execute('insert into explore_runs values (?,?,?)',
                      ('two', dump(dict(request, defer=True)), dump(deferred)))
            before = digest(c)
            self.assertEqual(loop.run(c, 'two', 1, 2, 3, defer=True), deferred)
            with self.assertRaisesRegex(ValueError, 'different parameters'):
                loop.run(c, 'two', 1, 2, 3)
            self.assertEqual(digest(c), before)

    def test_access_worker_single_and_multiple_actors(self):
        # Tiny upstream import fixture: exercises subprocess scope and result
        # shape, not the real BAKERRRR access rules.
        from rpg_world.upstream import run_worker
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / 'bakerrrr-fixture'
            for package in ('engine', 'game'):
                (project / package).mkdir(parents=True)
                (project / package / '__init__.py').touch()
            (project / 'engine/ecs.py').write_text('class ECS: pass\n')
            (project / 'game/property_access.py').write_text(
                'from dataclasses import dataclass\n'
                '@dataclass\nclass Access:\n    permitted: bool\n'
                'def evaluate_property_access(sim, actor, prop, *, x, y, z):\n'
                "    assert sim.structure_at(x, y, z)['building_id'] == prop['id']\n"
                '    return Access(actor == 1)\n')
            request = {'layout': {'rooms': [
                {'x': 0, 'y': 0, 'w': 3, 'h': 3, 'room_type': 'public'}]},
                'prop': {'id': 'fixture'}, 'hour': 12}
            self.assertEqual(run_worker(root, 'access', dict(request, actor=1)),
                             [{'room': 0, 'permitted': True}])
            self.assertEqual(run_worker(root, 'access', dict(request, actors=[1, 2])),
                             [{'actor': 1, 'room': 0, 'permitted': True},
                              {'actor': 2, 'room': 0, 'permitted': False}])

    def test_exploration_cli_cannot_bypass_scheduler(self):
        # The later recovered loop deliberately added this guard. Earlier
        # archived CLI versions lacked it, but may not reintroduce bypasses.
        import contextlib
        import io
        import json
        from unittest.mock import patch
        from rpg_world import environment
        from rpg_world.state import digest
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'checkpoint.db'
            with sqlite3.connect(path) as c:
                c.executescript('''
                    create table explore_position(actor integer);
                    create table explore_runs(id text, tick integer, result text);
                ''')
                plain_digest = digest(c)
            prefix = ['environment', '--sources', directory, '--db', str(path)]
            # No upstream runtime is needed to exercise these CLI gates.
            with patch.object(environment, 'Loop'), patch('sys.argv', prefix + ['verify']):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    environment.main()
                self.assertEqual(json.loads(output.getvalue()),
                                 {'digest': plain_digest, 'runs': []})
            with sqlite3.connect(path) as c:
                c.execute('create table sched_config(id integer)')
                protected_digest = digest(c)
            for command in (['verify'], ['run', 'probe'], ['retry', 'probe', 'objective']):
                with self.subTest(command=command[0]):
                    with patch.object(environment, 'Loop') as loop:
                        with patch('sys.argv', prefix + command):
                            with contextlib.redirect_stderr(io.StringIO()) as output:
                                with self.assertRaises(SystemExit) as rejected:
                                    environment.main()
                        self.assertEqual(rejected.exception.code, 2)
                        self.assertIn('direct loop CLI is disabled', output.getvalue())
                        loop.return_value.run.assert_not_called()
                        loop.return_value.retry.assert_not_called()
                    with sqlite3.connect(path) as c:
                        self.assertEqual(digest(c), protected_digest)

# Historical cartography
class CartographyTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:'); self.addCleanup(self.c.close)
  state=random.getstate(); self.addCleanup(random.setstate,state)
  self.ns={'get_map_value':lambda obj,skill:skill,'create_map':lambda obj,room,creator,cartography_lvl:N(id=uuid.uuid4().hex,gx=room.gx,gy=room.gy,value=obj.get_map_value(cartography_lvl))}
 def test_received(self):
  c=self.c; c.executescript('create table integration_map_reports(id,recipient,payload);create table actor_beliefs(actor_id,claim_id,stance,confidence);create table integration_received_maps(id primary key,actor,report,payload);')
  c.execute('insert into integration_map_reports values(?,?,?)',('r',645,json.dumps(dict(claim=908,content='A reports room 1:2 at local coordinates [99, 98]')))); c.execute("insert into actor_beliefs values(645,908,'accepts',.7)"); c.commit()
  before=digest(c); rows=apply_received(c,self.ns); self.assertEqual(json.loads(rows[0][3])['recorded'],[99,98]); self.assertFalse(json.loads(rows[0][3])['direct_observation']); c.rollback(); self.assertEqual(digest(c),before)
  self.assertEqual(apply_received(c,self.ns),rows); after=digest(c); self.assertEqual(apply_received(c,self.ns),rows); self.assertEqual(digest(c),after)
  c.execute("update actor_beliefs set stance='rejects'"); self.assertEqual(derive_received(c,645,self.ns),[]); self.assertEqual(derive_received(c,140,self.ns),[])
 def test_interior(self):
  c=self.c; c.executescript('create table integration_object_knowledge(room_id,receipt,tick,layout_hash,actor_id);create table integration_rooms(room_id,geometry,site_id);create table locations(id,notes);')
  c.execute('insert into locations values(1,?)',('layout',)); c.execute('insert into integration_rooms values(?,?,1)',('1:2',json.dumps(dict(x=3,y=4)))); c.execute('insert into integration_object_knowledge values(?,?,?,?,142)',('1:2','receipt',7,sha('layout')))
  rows=derive_interior(c,142,self.ns); self.assertEqual(rows,derive_interior(c,142,self.ns)); self.assertEqual(json.loads(rows[0][-1])['recorded'],[3,4]); self.assertEqual(derive_interior(c,645,self.ns),[]); self.assertNotEqual(rows,derive_interior(c,142,self.ns,1)); c.execute("update locations set notes='changed'"); self.assertRaises(AssertionError,derive_interior,c,142,self.ns)

# Map gated exploration
class ExplorationTests(unittest.TestCase):
    def test_map_gate_and_rollback(self):
        for correct in (False, True):
            with self.subTest(correct=correct), closing(sqlite3.connect(':memory:')) as c:
                c.executescript('create table actors(id,current_location_id); insert into actors values(142,5); create table locations(id integer primary key,name,kind,parent_location_id,notes); create table integration_checkpoint(id,day,payload,memory,sha256); create table integration_receipts(event_key primary key,day,result);')
                c.execute('insert into integration_checkpoint values(1,2,?,?,?)',(json.dumps({'location':5}),b'm',sha(b'm'))); c.commit()
                before=digest(c); calls=[]
                sim=SimpleNamespace(current_day=lambda c:2,SimEvent=lambda *a,**k:(a,k),log_event=lambda c,e:7)
                def path(mask,start,end):
                    calls.append('path'); return [(19,20)]
                def evaluate(state,check,context):
                    calls.append('check'); self.assertEqual(state['worldSeed'],0); self.assertEqual(context,5); return {'degree':'success'}
                layout={'tiles':[[8]*30 for _ in range(30)],'rooms':[]}
                c.execute('begin immediate'); result,s,h=explore(c,layout,{'correct':correct},sim,path,evaluate,lambda s,a,k:k)
                self.assertEqual(calls,['path','check'] if correct else [])
                self.assertEqual(result['position'],[19,20] if correct else None)
                self.assertEqual(c.execute('select count(*) from integration_receipts').fetchone()[0],1)
                self.assertEqual(json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]),s)
                c.rollback(); self.assertEqual(digest(c),before)

# Navigation mask
class NavigationMaskTests(unittest.TestCase):
    def setUp(self):
        self.layout = {'tiles': [[8, 14, 0], [20, 57, 59]], 'rooms': [
            dict(x=0,y=0,w=1,h=2,room_type='common_room'),
            dict(x=1,y=1,w=2,h=1,room_type='kitchen')]}
    def test_axis_dtype_and_policy(self):
        mask = public_room_mask(self.layout)
        np.testing.assert_array_equal(mask, [[1,1],[1,0],[0,0]])
        self.assertEqual(mask.dtype, np.int16)
    def test_independent_permissions(self):
        np.testing.assert_array_equal(navigation_mask(self.layout,[0]), [[0,0],[1,1],[0,1]])
        np.testing.assert_array_equal(navigation_mask(self.layout,[]), [[1,1],[1,1],[0,1]])
    def test_invalid_index(self):
        with self.assertRaises(IndexError): navigation_mask(self.layout,[2])
    def test_actor_projection_isolation(self):
        from rpg_world.environment import actor_navigation_mask
        rows=[dict(actor=142,room=1,permitted=False),dict(actor=645,room=0,permitted=False),dict(actor=142,room=0,permitted=True)]
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,142),public_room_mask(self.layout))
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,645),navigation_mask(self.layout,[0]))
        np.testing.assert_array_equal(actor_navigation_mask(self.layout,rows,999),navigation_mask(self.layout,[]))

# Physical chain profiles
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
            cmd=[*scenario_command('spatial_registry'),'access-worker','--bakerrrr',str(p)]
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

# Site transition
class SiteTransition(unittest.TestCase):
    def test_round_trip_and_rollback(self):
        with sqlite3.connect(':memory:') as c:
            c.executescript('create table integration_checkpoint(day,payload); create table actors(id,current_location_id); create table locations(id,notes,name); create table integration_position(actor_id,site_id,x,y,day); create table integration_receipts(event_key primary key,day,result); insert into actors values(142,5),(645,5);')
            raw=json.dumps(dict(tiles=[[8]*30 for _ in range(30)],rooms=[]))
            c.execute('insert into locations values(134,?,"site"),(5,null,"parent")',(raw,))
            s=dict(exploration=dict(actor=142,site=134,parent=5,layout_hash=sha(raw)),current_projection=dict(actors={},investigation={}))
            c.execute('insert into integration_checkpoint values(1,?)',(json.dumps(s),)); c.commit()
            def move(c,kind,a,loc): c.execute('update actors set current_location_id=? where id=?',(loc,a))
            def astar(mask,start,end): return [(19,y) for y in range(start[1]+(1 if end[1]>start[1] else -1),end[1]+(1 if end[1]>start[1] else -1),1 if end[1]>start[1] else -1)]
            def crash(code): raise RuntimeError(code)
            before=digest(c)
            with self.assertRaises(RuntimeError), c: apply(c,'entry',lambda c:1,move,astar,crash=crash)
            self.assertEqual(digest(c),before)
            with c: apply(c,'entry',lambda c:1,move,astar)
            after=digest(c)
            with c: apply(c,'entry',lambda c:1,move,astar)
            self.assertEqual(digest(c),after)
            notes=[]
            with c: apply(c,'rejoin',lambda c:1,move,astar,lambda *args:notes.append(args))
            self.assertEqual(c.execute('select current_location_id from actors where id=142').fetchone(),(5,))
            self.assertIsNone(c.execute('select * from integration_position').fetchone())
            self.assertEqual(len(notes),1)
    def test_mask(self):
        raw=json.dumps(dict(tiles=[[8,8],[8,8]],rooms=[dict(room_type='private',x=1,y=0,w=1,h=1)]))
        self.assertEqual(layout_mask(raw,sha(raw)).tolist(),[[1,1],[0,1]])
        with self.assertRaises(AssertionError): layout_mask(raw,'bad')

# Spatial registry
class SpatialRegistryTests(unittest.TestCase):
    def test_rooms_objects(self):
        with sqlite3.connect(':memory:') as c:
            self.addCleanup(c.close)
            c.execute('create table locations(id integer primary key,parent_location_id integer,notes text)')
            l={'rooms':[dict(x=0,y=0,w=25,h=30,room_type='common_room',connected_to=[])], 'tiles':[[8]*25 for _ in range(30)]}
            c.execute('insert into locations values(134,5,?)',(json.dumps(l),)); c.commit()
            self.assertEqual(len(execute(c,'rooms',rooms)),1)
            self.assertEqual(len(execute(c,'objects',lambda c:objects(c,{8:'TABLE'}))),750)
            c.execute("update integration_rooms set layout_hash='bad'")
            with self.assertRaises(AssertionError): objects(c,{8:'TABLE'})
    def test_invalid_links(self):
        c=sqlite3.connect(':memory:'); self.addCleanup(c.close)
        c.execute('create table locations(id,parent_location_id,notes)')
        c.execute('insert into locations values(134,5,?)',(json.dumps({'rooms':[{'connected_to':[1]}]}),))
        with self.assertRaises(AssertionError): rooms(c)

if __name__ == "__main__":
    unittest.main()
