"""Historical room, route and object projections; explicit trusted inputs."""
import argparse, ast, dataclasses, json, os, sqlite3, subprocess, sys, zipfile
from types import SimpleNamespace
from contextlib import closing
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup, sha
from rpg_world.environment import (navigation_mask,actor_navigation_mask,validated_rooms,rooms_containing,layout_objects,property_projection,room_navigation_preview,validate_navigation_path)
from rpg_world.upstream import object_codes_from_source,property_access_matrix
from rpg_world.world import register_site_layout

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
            return json.loads(subprocess.check_output([sys.executable,__file__,'access-worker',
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


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('profile',choices=(*SCHEMA,*CHAIN_PROFILES)); p.add_argument('--database',type=Path); p.add_argument('--output',type=Path); p.add_argument('--restore-worker',type=Path); p.add_argument('--world-zip',type=Path); p.add_argument('--brileta',type=Path); p.add_argument('--access-worker',type=Path); p.add_argument('--bakerrrr',type=Path); p.add_argument('--verify',action='store_true'); p.add_argument('--caerness',type=Path); p.add_argument('--autonomous-world',type=Path); p.add_argument('--access-report',type=Path); a=p.parse_args()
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
    cmd=[sys.executable,__file__,a.profile,'--database',str(f),'--verify']
    for flag,path in [('--world-zip',a.world_zip),('--brileta',a.brileta),('--access-worker',a.access_worker),('--bakerrrr',a.bakerrrr)]:
        if path: cmd.extend([flag,str(path)])
    subprocess.run(cmd,check=True); subprocess.run([sys.executable,str(a.restore_worker),str(f)],check=True)

if __name__=='__main__': main()
