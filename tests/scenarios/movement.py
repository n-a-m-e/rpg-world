"""Movement verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, scenario_path, exploration_command
import argparse, ast, dataclasses, json, os, sqlite3, subprocess, zipfile
from types import SimpleNamespace
from contextlib import closing
from rpg_world.state import backup, sha
from rpg_world.environment import (navigation_mask,actor_navigation_mask,validated_rooms,rooms_containing,layout_objects,property_projection,room_navigation_preview,validate_navigation_path)
from rpg_world.upstream import object_codes_from_source,property_access_matrix
from rpg_world.world import register_site_layout
import hashlib
from rpg_world.state import digest, verify_checkpoint, persist_checkpoint_payload, record_integration_receipt, historical_aevum_snapshot, persist_historical_aevum, historical_aeon_snapshot, persist_historical_aeon, verify_projection_registry
from tests.scenarios.expedition import historical_check, role_checks
from rpg_world.environment import public_room_mask, verified_public_room_mask, move_actor_verified, start_expedition, expedition_progress
from rpg_world.upstream import historical_aeon_worker
from rpg_world.state import has_integration_receipt
from rpg_world.environment import verified_public_room_mask as layout_mask
from rpg_world.upstream import run_worker

# Spatial registry
SITE = 134

def layout(c, parent=False):
    raw = c.execute('select notes from locations where id=134' + (' and parent_location_id=5' if parent else '')).fetchone()[0]
    return json.loads(raw), sha(raw)

def rooms(c):
    l,h = layout(c, True)
    out=[]
    for i,a in validated_rooms(l):
        out.append((f'134:0:{i}',SITE,i,h,json.dumps(a,sort_keys=True)))
    return out

def containing(rows,x,y):
    return rooms_containing(rows,x,y)

def objects(c,codes):
    l,h=layout(c)
    rows=c.execute('select room_id,layout_hash,geometry from integration_rooms where site_id=134').fetchall()
    assert all(hh==h for _,hh,_ in rows)
    geometry=[(rid,json.loads(g)) for rid,_,g in rows]
    return sorted((f'134:0:{x}:{y}',SITE,rid,x,y,kind,h) for rid,x,y,kind in layout_objects(l['tiles'],geometry,codes))


def codes_from_zip(path):
    with zipfile.ZipFile(path) as z:
        source=z.read('autonomous_world-main/game/settings.py').decode()
    return object_codes_from_source(source)


def route(c,astar):
    l,h=layout(c)
    rows=c.execute('select room_id,room_index,layout_hash,geometry from integration_rooms order by room_index').fetchall()
    assert len(rows)==len(l['rooms'])
    geometry=[]
    denied=[]
    for rid,i,hh,g in rows:
        a=json.loads(g); assert hh==h and a==l['rooms'][i]
        geometry.append((rid,a))
        if a['room_type'] not in ('common_room','entry_hall','stairwell'): denied.append(i)
    mask=navigation_mask(l,denied)
    start=(19,28);end=(19,20)
    path=[start]+[tuple(map(int,q)) for q in astar(mask,start,end)]
    assert path[-1]==end and all(mask[q] for q in path)
    validate_navigation_path(mask,start,path[1:],destination=end)
    assert not mask[24,20] and not astar(mask,start,(24,20))
    hits=[containing(geometry,*q) for q in path]; assert all(len(x)<=1 for x in hits)
    return dict(site=SITE,tick=c.execute('select tick from integration_clock').fetchone()[0],layout_hash=h,path=[list(q) for q in path],rooms=[x[0] if x else None for x in hits],permission_policy='configured public rooms only',preview=True)

def access(c, astar, worker):
    l,h=layout(c)
    tick=c.execute('select tick from integration_clock').fetchone()[0]
    policy=json.loads(c.execute('select policy from integration_access_policy where site=134').fetchone()[0])
    rooms=c.execute('select room_id,room_index,layout_hash,geometry from integration_rooms order by room_index').fetchall()
    assert all(hh==h and json.loads(g)==l['rooms'][i] for _,i,hh,g in rooms)
    actors=[142,645]
    assert all(c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==5 for a in actors)
    prop=property_projection('134',policy['owner'],policy['hours'],l)
    rows=worker(dict(layout=l,prop=prop,actors=actors,hour=tick%48//2))
    paths={}
    for a in actors:
        mask=actor_navigation_mask(l,rows,a)
        paths[str(a)]={name:[list(map(int,q)) for q in astar(mask,(19,28),end)] if mask[19,28] and mask[end] else [] for name,end in [('common',(19,20)),('kitchen',(24,20))]}
    return dict(tick=tick,policy=policy,layout_hash=h,rows=rows,paths=paths)


def execute_access(c,project):
    c.execute('pragma foreign_keys=on')
    with c:
        c.execute('create table integration_access_policy(site integer primary key references locations(id),policy text not null)')
        c.execute(SCHEMA['access'])
        c.execute('insert into integration_access_policy values(134,?)',(json.dumps(dict(owner=None,hours=[0,23],provenance='configured provisional public inn; no owner asserted')),))
        v=project(c)
        c.execute('insert into integration_access_projection values(134,?)',(json.dumps(v,sort_keys=True),))
    c.execute('begin')
    try:
        c.execute('update integration_access_policy set policy=?',(json.dumps(dict(owner=142,hours=[14,2],provenance='counterfactual only')),))
        w=project(c)
        assert w!=v
        print('counterfactual',w['paths'])
    finally:
        c.rollback()
    verify(c,'access',project)
    return v

SCHEMA={
 'access':'create table integration_access_projection(site integer primary key references integration_access_policy(site),payload text not null)',
 'rooms':'create table integration_rooms(room_id text primary key,site_id integer references locations(id),room_index integer,layout_hash text,geometry text,unique(site_id,room_index))',
 'objects':'create table integration_objects(object_id text primary key,site_id integer references locations(id),room_id text references integration_rooms(room_id),x integer,y integer,kind text,layout_hash text,unique(site_id,x,y))',
 'route':'create table integration_room_route(site integer primary key references locations(id),payload text not null)'}

def stored(c,profile):
    if profile=='access': return json.loads(c.execute('select payload from integration_access_projection').fetchone()[0])
    if profile=='route': return json.loads(c.execute('select payload from integration_room_route').fetchone()[0])
    return c.execute('select * from integration_'+profile+' order by '+('room_index' if profile=='rooms' else 'object_id')).fetchall()

def verify(c,profile,project):
    assert project(c)==stored(c,profile)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()

def execute(c,profile,project):
    if profile=='access': return execute_access(c,project)
    c.execute('pragma foreign_keys=on'); c.execute(SCHEMA[profile]); c.commit()
    v=project(c)
    if profile=='route': c.execute('insert into integration_room_route values(?,?)',(SITE,json.dumps(v,sort_keys=True)))
    else: c.executemany('insert into integration_'+profile+' values('+','.join('?' for _ in range(5 if profile=='rooms' else 7))+')',v)
    c.commit(); verify(c,profile,project)
    c.execute('begin')
    try:
        if profile=='rooms':
            c.execute("update locations set notes=json_set(notes,'$.rooms[0].room_type','test') where id=134"); assert project(c)!=v
        else:
            c.execute("update integration_rooms set layout_hash='invalid' where room_index=0" if profile=='route' else "update locations set notes=json_set(notes,'$.tiles[20][19]',17) where id=134")
            try: project(c)
            except AssertionError: pass
            else: raise AssertionError('stale accepted')
    finally: c.rollback()
    verify(c,profile,project)
    return v

CHAIN_PROFILES = ('spatial', 'access-chain', 'navigation-chain', 'access-worker')
HOURS = (16, 8)
ACTORS = (99, 140)


def encoded(value):
    if dataclasses.is_dataclass(value): return dataclasses.asdict(value)
    if hasattr(value, 'tolist'): return value.tolist()
    if hasattr(value, '__dict__'): return vars(value)
    raise TypeError(type(value).__name__)


def spatial(c, dungeon, interior):
    sites = []
    for kind in ('house', 'tavern', 'castle', 'dungeon'):
        def generate():
            return dungeon(10, 20, 42) if kind == 'dungeon' else interior(kind, kind, seed=42, num_residents=6)
        value = generate()
        serial = lambda v: json.dumps(v, default=encoded, sort_keys=True)
        raw = serial(value)
        repeat = raw == serial(generate())
        assert repeat, f'Non-deterministic {kind} layout'
        loc=register_site_layout(c,15,f'Test spatial {kind}',raw)
        restored = c.execute('select notes from locations where id=?', (loc,)).fetchone()[0]
        assert raw == restored
        count = sum(len(f.rooms) for f in value.floors) if kind == 'dungeon' else len(value.rooms)
        sites.append(dict(kind=kind, location=loc, rooms=count, bytes=len(raw.encode()),
                          repeat=repeat, roundtrip=raw==restored, sha256=sha(raw)))
    return dict(sites=sites, **database_checks(c))


def access_worker(l, evaluate, ECS):
    prop=property_projection('tavern',99,[14,2],l)
    return property_access_matrix(l,prop,ACTORS,HOURS,evaluate,ECS,include_hour=True,fresh_per_room=True)


def database_checks(c):
    result=dict(integrity=c.execute('pragma integrity_check').fetchone()[0],
                fk=len(c.execute('pragma foreign_key_check').fetchall()))
    assert result == dict(integrity='ok',fk=0)
    return result


def access_matrix(l, rows):
    expected=[(h,a,i) for h in HOURS for a in ACTORS for i in range(len(l['rooms']))]
    assert len(expected)==48 and [(r['hour'],r['actor'],r['room']) for r in rows]==expected
    assert all(isinstance(r['permitted'],bool) for r in rows)


def access_chain(c, worker, simulation):
    loc,raw=c.execute("select id,notes from locations where name='Test spatial tavern'").fetchone()
    rows=worker(raw)
    assert rows==worker(raw), 'Non-deterministic access assessments'
    access_matrix(json.loads(raw),rows)
    for r in rows:
        r['event_id']=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),
            'property_access_assessment','Property access assessment',json.dumps(r),
            source_actor_id=r['actor'],location_id=loc,visibility='private'))
    result=dict(location=loc, rows=rows, repeat=True, **database_checks(c))
    c.execute('create table integration_spatial_access_receipt(site integer primary key references locations(id),layout_hash text not null,payload text not null)')
    c.execute('insert into integration_spatial_access_receipt values(?,?,?)',
              (loc,sha(raw),json.dumps(result,sort_keys=True)))
    return result


def navigation_chain(c, access_report, astar, simulation):
    loc,layout_hash,payload=c.execute('select site,layout_hash,payload from integration_spatial_access_receipt').fetchone()
    stored=json.loads(payload)
    assert stored['location']==loc and stored['repeat']
    if access_report is not None:assert access_report==stored, 'Access report differs from authoritative receipt'
    access_report=stored
    raw=c.execute("select notes from locations where id=? and name='Test spatial tavern'",(loc,)).fetchone()
    assert raw is not None and sha(raw[0])==layout_hash, 'Layout changed since access assessment'
    l=json.loads(raw[0]);access_matrix(l,access_report['rows'])
    base=navigation_mask(l,[]);start=(l['entry_x'],l['entry_y']);rows=[]
    for hour in HOURS:
        assessments=[r for r in access_report['rows'] if r['hour']==hour]
        for actor in ACTORS:
            cost=actor_navigation_mask(l,assessments,actor)
            denied={r['room'] for r in assessments if r['actor']==actor and not r['permitted']}
            for i,room in enumerate(l['rooms']):
                permitted=i not in denied
                preview=room_navigation_preview(base,cost,room,start,astar,permitted=permitted)
                r=dict(actor=actor,hour=hour,room=i,kind=room['room_type'],permitted=permitted,**preview)
                r['event_id']=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),
                    'navigation_plan','Navigation plan',json.dumps(r),source_actor_id=actor,
                    location_id=loc,visibility='private'))
                rows.append(r)
    return dict(rows=rows,start=start,**database_checks(c))


def run_chain(a,p):
    # BAKERRRR's engine/game namespaces must not share a process with Caerness.
    if a.profile=='access-worker':
        if not a.bakerrrr:p.error('--bakerrrr required')
        sys.path.insert(0,str(a.bakerrrr.resolve(strict=True)))
        from game.property_access import evaluate_property_access
        from engine.ecs import ECS
        print(json.dumps(access_worker(json.load(sys.stdin),evaluate_property_access,ECS)))
        return
    if not all((a.database,a.output,a.caerness)):p.error('--database, --output and --caerness required')
    if a.verify:p.error('--verify not supported for experimental chain profiles')
    sys.path.insert(0,str(a.caerness.resolve(strict=True)))
    from engine import db,simulation
    if a.profile=='spatial':
        if not a.autonomous_world:p.error('--autonomous-world required')
        sys.path.insert(0,str(a.autonomous_world.resolve(strict=True)))
        from game.world.dungeon_gen import generate_dungeon_for_location
        from game.systems.interior_gen import generate_realistic_interior
        run=lambda c:spatial(c,generate_dungeon_for_location,generate_realistic_interior)
        filename,report='spatial.db','spatial.json'
    elif a.profile=='access-chain':
        if not a.bakerrrr:p.error('--bakerrrr required')
        def worker(raw):
            return json.loads(subprocess.check_output([*scenario_command('spatial_registry'),'access-worker',
                '--bakerrrr',str(a.bakerrrr.resolve(strict=True))],input=raw,text=True))
        run=lambda c:access_chain(c,worker,simulation)
        filename,report='access.db','results.json'
    else:
        if not a.brileta:p.error('--brileta required')
        sys.path.insert(0,str(a.brileta.resolve(strict=True)))
        from brileta.util.pathfinding import _astar
        access_report=json.loads(a.access_report.read_text()) if a.access_report else None
        run=lambda c:navigation_chain(c,access_report,_astar,simulation)
        filename,report='navigation.db','results.json'
    a.output.mkdir(parents=True,exist_ok=False);f=a.output/filename;backup(a.database,f)
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        os.environ['CAERNESS_DB_PATH']=str(f.resolve())
        with closing(db.connect()) as c,c:
            c.execute('pragma foreign_keys=on');c.execute('begin immediate')
            result=run(c)
        with closing(db.connect()) as c:database_checks(c)
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (a.output/report).write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


def spatial_registry_main():
    p=argparse.ArgumentParser(description='Historical room, route and object projections; explicit trusted inputs.'); p.add_argument('profile',choices=(*SCHEMA,*CHAIN_PROFILES)); p.add_argument('--database',type=Path); p.add_argument('--output',type=Path); p.add_argument('--restore-worker',type=Path); p.add_argument('--world-zip',type=Path); p.add_argument('--brileta',type=Path); p.add_argument('--access-worker',type=Path); p.add_argument('--bakerrrr',type=Path); p.add_argument('--verify',action='store_true'); p.add_argument('--caerness',type=Path); p.add_argument('--autonomous-world',type=Path); p.add_argument('--access-report',type=Path); a=p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if a.profile in CHAIN_PROFILES:return run_chain(a,p)
    if not a.database:p.error('--database required')
    project=rooms
    if a.profile=='objects':
        if not a.world_zip: p.error('--world-zip required')
        codes=codes_from_zip(a.world_zip); project=lambda c:objects(c,codes)
    elif a.profile in ('route','access'):
        if not a.brileta: p.error('--brileta required')
        sys.path.insert(0,str(a.brileta.resolve(strict=True))); from brileta.util.pathfinding import _astar
        project=lambda c:route(c,_astar)
        if a.profile=='access':
            if not a.access_worker or not a.bakerrrr: p.error('--access-worker and --bakerrrr required')
            def worker(payload):
                return json.loads(subprocess.check_output([sys.executable,str(a.access_worker.resolve(strict=True))],input=json.dumps(payload).encode(),env={**os.environ,'PYTHONPATH':str(a.bakerrrr.resolve(strict=True))}))
            project=lambda c:access(c,_astar,worker)
    if a.verify:
        with closing(sqlite3.connect(a.database.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as c: verify(c,a.profile,project)
        return
    if not a.output or not a.restore_worker: p.error('--output and --restore-worker required')
    a.output.mkdir(parents=True,exist_ok=False); f=a.output/'world.db'; backup(a.database,f)
    with closing(sqlite3.connect(f)) as c:
        v=execute(c,a.profile,project); print(json.dumps(v)); print('clock',c.execute('select * from integration_clock').fetchall())
    cmd=[*scenario_command('spatial_registry'),a.profile,'--database',str(f),'--verify']
    for flag,path in [('--world-zip',a.world_zip),('--brileta',a.brileta),('--access-worker',a.access_worker),('--bakerrrr',a.bakerrrr)]:
        if path: cmd.extend([flag,str(path)])
    subprocess.run(cmd,check=True); subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)

# Movement profiles
def roundtrip(f,args,ecology,_astar,apply_awake_need_drift):
    with closing(sqlite3.connect(f)) as c, c:
     c.execute('pragma foreign_keys=on');c.execute('begin immediate');t,d=c.execute('select tick,day from integration_clock').fetchone();v=json.loads(c.execute('select payload from integration_access_projection').fetchone()[0]);raw=c.execute('select notes from locations where id=134').fetchone()[0];assert v['tick']==t and v['layout_hash']==sha(raw.encode());l=json.loads(raw);mask=actor_navigation_mask(l,v['rows'],142)
     path=[list(map(int,q)) for q in _astar(mask,(19,28),(19,20))];back=[list(map(int,q)) for q in _astar(mask,(19,20),(19,28))];assert path==v['paths']['142']['common'] and len(back)==8
     assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5
     validate_navigation_path(mask,(19,28),path,destination=(19,20));validate_navigation_path(mask,(19,20),back,destination=(19,28))
     move_actor_verified(c,ecology._move_subject,142,134,origin=5)
     c.execute('insert into integration_position values(?,?,?,?,?)',(142,134,19,20,d));assert c.execute('select x,y from integration_position where actor_id=142').fetchone()==(19,20)
     move_actor_verified(c,ecology._move_subject,142,5,origin=134);c.execute('delete from integration_position where actor_id=142')
     nt=t+1;assert nt//48==d
     _,_,_,ch,_=historical_aevum_snapshot(c,d,expected_tick=t)
     c.execute('update integration_clock set tick=?',(nt,));apply_awake_need_drift(ch,.5);persist_historical_aevum(c,nt,ch)
     _,snap,rng=historical_aeon_snapshot(c)
     x=historical_aeon_worker(args.aeon_worker,snap,rng,nt);assert not x['results'];persist_historical_aeon(c,nt,x)
     result=dict(actor=142,site=134,path=path,return_path=back,tick_before=t,tick_after=nt,final_location=5,access_policy=v['policy'],duration_configured=True);s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);s['access_roundtrip']=result;s['current_projection']['action_tick']=nt;s['current_projection']['plan_status']='invalidated';verify_projection_registry(c,s);persist_checkpoint_payload(c,s);record_integration_receipt(c,f'access-roundtrip:{t}',d,'exploration');assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit();print(json.dumps(result,indent=2))
    subprocess.run([sys.executable,str(args.restore_worker),str(f)],check=True)

def persistent(f,args,db,ecology,_astar):
    os.environ['CAERNESS_DB_PATH']=str(f)
    with closing(db.connect()) as c, c:
     c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);e=s['exploration'];site=e['site'];parent=e['parent'];actor=e['actor'];layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0];assert hashlib.sha256(layout.encode()).hexdigest()==e['layout_hash'];l=json.loads(layout)
     mask=public_room_mask(l)
     loc=lambda:c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]
     assert loc()==parent;path=_astar(mask,(19,28),(19,20));assert len(path)==8
     c.execute('create table if not exists integration_position(actor_id integer primary key references actors(id),site_id integer not null references locations(id),x integer,y integer,day integer)')
     validate_navigation_path(mask,(19,28),path,destination=(19,20))
     move_actor_verified(c,ecology._move_subject,actor,site,origin=parent)
     c.execute('insert into integration_position values(?,?,?,?,?)',(actor,site,19,28,d));c.commit()
    steps=[]
    for q in path:
     with closing(db.connect()) as c, c:
      c.execute('begin immediate');old=c.execute('select site_id,x,y from integration_position where actor_id=?',(actor,)).fetchone();assert c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]==old[0]==site;validate_navigation_path(mask,old[1:],[q])
      c.execute('update integration_position set x=?,y=? where actor_id=?',(*q,actor));s['current_projection']['locations'][0]=site;s['current_projection']['interior_position']=list(q);s['current_projection']['plan_status']='invalidated: location changed';s['location']=site;persist_checkpoint_payload(c,s);c.commit();steps.append(list(q))
    with closing(db.connect()) as c, c:
     assert list(c.execute('select x,y from integration_position').fetchone())==steps[-1];assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();assert json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['current_projection']['interior_position']==steps[-1]
    result=dict(day=d,actor=actor,parent=parent,site=site,steps=steps,integrity='ok',foreign_keys=0);(args.output/'results.json').write_text(json.dumps(result,indent=2));print(result)

def explore(c, layout, mapping, simulation, astar, evaluate_action, make_context):
    """Historical map-gated exploration; caller owns the transaction."""
    raw = json.dumps(layout, sort_keys=True)
    d, s, blob = verify_checkpoint(c, simulation.current_day(c))
    loc = c.execute('select current_location_id from actors where id=142').fetchone()[0]
    assert loc == s['location']
    site=register_site_layout(c,loc,'Mornlight inn',raw)
    path, position, degree = [], None, None
    if mapping['correct']:
        mask = public_room_mask(layout)
        path = astar(mask,(19,28),(19,20))
        assert path and all(mask[tuple(q)] for q in path)
        path = [list(map(int,q)) for q in path]
        position = [19,20]
        # Preserve historical fixed seed, epoch and context; not the preview seed policy.
        degree = historical_check(evaluate_action,make_context)['degree']
    result = dict(day=d,actor=142,parent=loc,site=site,map=mapping,path=path,position=position,check=degree,layout_hash=sha(raw))
    result['event'] = simulation.log_event(c,simulation.SimEvent(d,'interior_exploration','Interior exploration',json.dumps(result),source_actor_id=142,location_id=loc,visibility='private'))
    s['exploration'] = result
    record_integration_receipt(c,f'exploration:{d}',d,'exploration')
    persist_checkpoint_payload(c,s,checkpoint_id=1)
    return result, s, sha(blob)


def exploration_profile(args, db, simulation, astar, evaluate_action, make_context):
    layout = json.loads(subprocess.check_output([sys.executable,str(args.layout_worker)]))
    results = []
    for skill in (1,100):
        f = args.output / f'{skill}.db'
        backup(args.database,f)
        os.environ['CAERNESS_DB_PATH'] = str(f.resolve())
        mapping = json.loads(subprocess.check_output([*scenario_command('exploration_worker'),'map',str(skill),'--source-root',str(args.source_root)]))
        with closing(db.connect()) as c, c:
            c.execute('begin immediate')
            result,s,h = explore(c,layout,mapping,simulation,astar,evaluate_action,make_context)
        with closing(db.connect()) as c:
            assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
            assert not c.execute('pragma foreign_key_check').fetchall()
            assert json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])==s
            assert c.execute('select notes from locations where id=?',(result['site'],)).fetchone()[0]==json.dumps(layout,sort_keys=True)
            assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==h
            assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==result['parent']
        result['reload']=True
        results.append(result)
    (args.output/'results.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))


def exit_site(c,ecology,astar,*,crash=False):
    """Historical exit is atomic with removing transient indoor position."""
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    s=json.loads(raw);e=s['exploration'];actor=e['actor'];site=e['site'];parent=e['parent']
    pos=c.execute('select x,y from integration_position where actor_id=?',(actor,)).fetchone()
    loc=c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]
    if pos is None:
        assert loc==parent;return None
    assert loc==site
    layout=c.execute('select notes from locations where id=?',(site,)).fetchone()[0]
    mask=verified_public_room_mask(layout,e['layout_hash'])
    path=[tuple(map(int,q)) for q in astar(mask,tuple(pos),(19,28))]
    assert len(path)==8 and path[-1]==(19,28)
    validate_navigation_path(mask,pos,path,destination=(19,28))
    for q in path:
        c.execute('update integration_position set x=?,y=? where actor_id=?',(*q,actor))
    move_actor_verified(c,ecology._move_subject,actor,parent,origin=site)
    if crash:os._exit(74)
    c.execute('delete from integration_position where actor_id=?',(actor,))
    s['location']=parent
    s['current_projection']['locations'][0]=parent
    s['current_projection'].update(interior_position=None,plan_status='invalidated: location changed')
    result=dict(day=d,actor=actor,site=site,parent=parent,path=[list(q) for q in path])
    s['exit']=result;persist_checkpoint_payload(c,s)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def exit_profile(args,db,ecology,astar):
    p=args.output.resolve()
    def act(f,crash=False):
        previous=os.environ.get('CAERNESS_DB_PATH');os.environ['CAERNESS_DB_PATH']=str(f)
        try:
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                return exit_site(c,ecology,astar,crash=crash)
        finally:
            if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
            else:os.environ['CAERNESS_DB_PATH']=previous
    def snap(f):
        with closing(sqlite3.connect(f.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
            assert not c.execute('pragma foreign_key_check').fetchall()
            return digest(c)
    if args.exit_child:
        act(args.exit_child.resolve(strict=True),args.crash);return
    p.mkdir(parents=True,exist_ok=False)
    files=[p/'continuous.db',p/'recovered.db']
    for f in files:backup(args.database,f)
    before=snap(files[1]);act(files[0])
    cmd=[*scenario_command('movement_profiles'),'--profile','exit','--database',str(args.database.resolve()),
         '--output',str(p),'--caerness-source',str(args.caerness_source.resolve()),
         '--brileta-source',str(args.brileta_source.resolve()),'--exit-child',str(files[1])]
    assert subprocess.run([*cmd,'--crash']).returncode==74
    assert snap(files[1])==before
    subprocess.run(cmd,check=True);after=snap(files[1]);assert snap(files[0])==after
    act(files[1]);assert snap(files[1])==after
    with closing(sqlite3.connect(files[1].as_uri()+'?mode=ro',uri=True)) as c:
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
        assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==5
        assert not c.execute('select * from integration_position').fetchall()
    result=dict(exit=s['exit'],rollback=True,full_sql_dump_equal=True,duplicate_noop=True,integrity='ok',foreign_keys=0,sha256=after)
    (p/'results.json').write_text(json.dumps(result,indent=2));print(result)


def physical_expedition(c, actors, simulation, ecology, evaluate_action, make_context):
    day=simulation.current_day(c);origin,target=51,5
    assert ecology.find_route_path(c,origin,target), 'No native regional route'
    assert all(c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==origin for a in actors)
    if not c.in_transaction:c.execute('begin')
    plans=start_expedition(c,ecology,actors,target,{'experiment':'expedition','invitation':119})
    arrivals={};trace=[]
    for _ in range(60):
        simulation.advance_connection(c,1);now=simulation.current_day(c)
        progress=expedition_progress(c,plans,target=target);rows=progress['plans']
        trace.append([now,[(x['subject_id'],x['status'],x['current_location_id']) for x in rows]])
        for actor,x in zip(actors,rows):
            if x['status']=='arrived':arrivals.setdefault(actor,now)
        if progress['arrived']:break
    checks=role_checks(actors,evaluate_action,make_context) if len(arrivals)==len(actors) else {}
    integrity=c.execute('pragma integrity_check').fetchone()[0]
    fk=len(c.execute('pragma foreign_key_check').fetchall());assert integrity=='ok' and fk==0
    return dict(start=day,end=simulation.current_day(c),
                destination=dict(c.execute('select id,name from locations where id=?',(target,)).fetchone()),
                arrivals=arrivals,positions=[dict(x) for x in c.execute(
                    'select id,name,current_location_id,status from actors where id in (140,645)')],
                checks=checks,trace=trace,integrity=integrity,fk=fk)


def physical_expedition_profile(args,db,simulation,ecology,evaluate_action,make_context):
    args.output.mkdir(parents=True,exist_ok=False)
    prior=os.environ.get('CAERNESS_DB_PATH');out={}
    try:
        for branch,actors in [('20',[140,645]),('90',[140])]:
            f=args.output/(branch+'.db');backup(args.database/(branch+'.db'),f)
            os.environ['CAERNESS_DB_PATH']=str(f.resolve())
            with closing(db.connect()) as c,c:
                c.row_factory=sqlite3.Row
                c.execute('pragma foreign_keys=on');c.execute('begin immediate')
                out[branch]=physical_expedition(c,actors,simulation,ecology,evaluate_action,make_context)
            with closing(db.connect()) as c:
                assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
                assert not c.execute('pragma foreign_key_check').fetchall()
                for actor in out[branch]['arrivals']:
                    assert c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]==5
    finally:
        if prior is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=prior
    (args.output/'results.json').write_text(json.dumps(out,indent=2))
    print(json.dumps({k:{a:b for a,b in v.items() if a!='trace'} for k,v in out.items()},indent=2))


def movement_profiles_main():
    p=argparse.ArgumentParser(description='Historical access roundtrip and persistent movement profiles; trusted inputs only.')
    p.add_argument('--profile',choices=['roundtrip','persistent','exploration','exit','physical-expedition'],required=True)
    for name in ('database','output','caerness-source'):
        p.add_argument('--'+name,type=Path,required=True)
    for name in ('brileta-source','aevum-source','aeon-worker','restore-worker','loom-source','layout-worker','source-root'):
        p.add_argument('--'+name,type=Path)
    p.add_argument('--exit-child',type=Path,help=argparse.SUPPRESS)
    p.add_argument('--crash',action='store_true',help=argparse.SUPPRESS)
    args=p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if args.exit_child and args.profile!='exit':p.error('Exit profile required')
    if args.crash and not args.exit_child:p.error('Crash only supported for child')
    if args.profile=='roundtrip' and not all((args.aevum_source,args.aeon_worker,args.restore_worker)):
        p.error('roundtrip requires --aevum-source, --aeon-worker and --restore-worker')
    if args.profile=='exploration' and not all((args.loom_source,args.layout_worker,args.source_root)):
        p.error('exploration requires --loom-source, --layout-worker and --source-root')
    if args.profile=='physical-expedition' and not args.loom_source:p.error('--loom-source required')
    if args.profile!='physical-expedition' and not args.brileta_source:p.error('--brileta-source required')
    sys.path[:0]=[str(x.resolve()) for x in (args.caerness_source,args.brileta_source,args.aevum_source,args.loom_source) if x]
    from engine import db,ecology
    if args.profile=='physical-expedition':
        from engine import simulation
        from loom_engine.ruleset_ast import evaluate_action,make_context
        return physical_expedition_profile(args,db,simulation,ecology,evaluate_action,make_context)
    from brileta.util.pathfinding import _astar
    if args.profile=='exit':return exit_profile(args,db,ecology,_astar)
    args.output.mkdir(parents=True,exist_ok=False)
    if args.profile=='exploration':
        from engine import simulation
        from loom_engine.ruleset_ast import evaluate_action,make_context
        exploration_profile(args,db,simulation,_astar,evaluate_action,make_context)
        return
    f=args.output/'world.db'
    backup(args.database,f)
    if args.profile=='roundtrip':
        from aevum.axiom.resolution import apply_awake_need_drift
        roundtrip(f,args,ecology,_astar,apply_awake_need_drift)
    else:
        persistent(f,args,db,ecology,_astar)

# Site transition
def snap(f):
    with closing(sqlite3.connect(f.resolve().as_uri()+'?mode=ro', uri=True)) as c:
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert not c.execute('pragma foreign_key_check').fetchall()
        return digest(c)


def apply(c, profile, current_day, move, astar, note=None, crash=None):
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    s=json.loads(raw); e=s['exploration']; v=s['current_projection']
    a,site,parent=(e[k] for k in ('actor','site','parent'))
    entry=profile=='entry'
    key=f'entry:{d}:{a}:{site}' if entry else f'rejoin:{d}:142:645'
    if entry: assert d==current_day(c)
    if has_integration_receipt(c,key): return
    if not entry: assert d==current_day(c)
    start=(19,28) if entry else tuple(c.execute('select x,y from integration_position where actor_id=?',(a,)).fetchone())
    assert c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]==(parent if entry else site)
    mask=layout_mask(c.execute('select notes from locations where id=?',(site,)).fetchone()[0],e['layout_hash'])
    destination=(19,20) if entry else (19,28)
    path=astar(mask,start,destination); assert len(path)==8
    old=validate_navigation_path(mask,start,path,destination=destination)
    move(c,'actor',a,site if entry else parent)
    if not entry: c.execute('delete from integration_position where actor_id=?',(a,))
    if crash: crash(78 if entry else 79)
    if entry:
        c.execute('insert into integration_position values(?,?,?,?,?)',(a,site,*old,d))
        v['exploration']=dict(day=d,actor=a,site=site,position=list(old),path=[list(q) for q in path])
        v['investigation_status']='last observation retained; current perception requires revalidation'
    else:
        loc=c.execute('select current_location_id from actors where id=645').fetchone()[0]; assert loc==parent
        name=c.execute('select name from locations where id=?',(loc,)).fetchone()[0]
        note(v['investigation'],'645','Sable Pike',str(loc),name,'unknown','co-location proxy after exit',d,d)
        v['exploration']=dict(day=d,actor=a,site=None,position=None,exit_path=[list(q) for q in path])
        v['investigation_status']='refreshed using co-location proxy'
        v['perception_gate']=dict(day=d,observer=a,subject=645,direct_observation_allowed=True,reason='same authoritative location; proxy only')
    v['actors'][str(a)]=site if entry else parent
    v['status']='specialist plans require revalidation after movement'
    record_integration_receipt(c,key,d,'entry' if entry else 'rejoin')
    persist_checkpoint_payload(c,s,sort_keys=True)


def site_transition_main():
    p=argparse.ArgumentParser(description='Historical cross-entry and rejoin recovery profiles; trusted fixtures only.')
    for name in ('caerness-source','brileta-source','database','output','restore-worker'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--onesim-source',type=Path)
    p.add_argument('--profile',choices=['entry','rejoin'],required=True)
    p.add_argument('--worker',type=Path); p.add_argument('--crash',action='store_true')
    a=p.parse_args()
    if a.profile=='rejoin' and not a.onesim_source: p.error('rejoin requires --onesim-source')
    sys.path[:0]=[str(x.resolve()) for x in (a.caerness_source,a.brileta_source,a.onesim_source) if x]
    from engine import db,ecology,simulation
    from brileta.util.pathfinding import _astar
    note=None
    if a.profile=='rejoin':
        from onesim.tom import note_perception as note
    def act(f,crash=False):
        os.environ['CAERNESS_DB_PATH']=str(f.resolve())
        with closing(db.connect()) as c, c:
            c.execute('begin immediate')
            apply(c,a.profile,simulation.current_day,ecology._move_subject,_astar,note,os._exit if crash else None)
    if a.worker: act(a.worker,a.crash); return
    a.output.mkdir(parents=True,exist_ok=False)
    continuous,recovered=(a.output/x for x in ('continuous.db','recovered.db'))
    for f in (continuous,recovered): backup(a.database,f)
    before=snap(recovered); act(continuous)
    cmd=[*scenario_command('site_transition'),*sys.argv[1:],'--worker',str(recovered)]
    assert subprocess.run(cmd+['--crash']).returncode==(78 if a.profile=='entry' else 79)
    assert snap(recovered)==before
    subprocess.run(cmd,check=True); after=snap(recovered); assert snap(continuous)==after
    act(recovered); assert snap(recovered)==after
    with closing(sqlite3.connect(recovered)) as c:
        s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]); verify_projection_registry(c,s)
        loc=c.execute('select current_location_id from actors where id=142').fetchone()[0]
        pos=c.execute('select site_id,x,y from integration_position where actor_id=142').fetchone()
        if a.profile=='entry':
            assert loc==134 and pos==(134,19,20)
            result=dict(exploration=s['current_projection']['exploration'],political=s['current_projection']['political']['rivalries'])
        else:
            assert loc==5 and pos is None
            result=dict(projection=s['current_projection'])
    result.update(rollback=True,replay=True,duplicate_noop=True,sql_hash=after,economic_restore=json.loads(subprocess.check_output([sys.executable,str(a.restore_worker),str(recovered)])))
    (a.output/'results.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2))

# Exploration worker
def exploration_worker_main():
    parser=argparse.ArgumentParser(description='Historical exploration, espionage and social worker')
    parser.add_argument('mode',choices=['map','spy','social','vote'])
    parser.add_argument('value')
    parser.add_argument('extra',nargs='*',help='Additional member IDs and votes for vote mode')
    parser.add_argument('--spy-profile',choices=['historical','council'],default='historical')
    parser.add_argument('--source-root',type=Path,required=True)
    args=parser.parse_args()
    if args.mode=='vote' and len(args.extra)!=5:parser.error('vote requires three member IDs and three votes')
    if args.mode!='vote' and args.extra:parser.error('Unexpected positional arguments')
    print(json.dumps(run_worker(args.source_root,'historical_exploration',dict(mode=args.mode,
        value=args.value,extra=args.extra,spy_profile=args.spy_profile))))

if __name__ == "__main__":
    dispatch({
        'spatial_registry': spatial_registry_main,
        'movement_profiles': movement_profiles_main,
        'site_transition': site_transition_main,
        'exploration_worker': exploration_worker_main,
    })
