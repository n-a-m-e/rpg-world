"""Historical access roundtrip and persistent movement profiles; trusted inputs only."""
import argparse, json, os, sqlite3, subprocess, sys, hashlib
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rpg_world.state import backup, sha, digest, verify_checkpoint, persist_checkpoint_payload, record_integration_receipt,historical_aevum_snapshot,persist_historical_aevum,historical_aeon_snapshot,persist_historical_aeon,verify_projection_registry
from migration.consolidated.loom_checks import historical_check, role_checks
from rpg_world.environment import (public_room_mask,actor_navigation_mask,verified_public_room_mask,validate_navigation_path,move_actor_verified,start_expedition,expedition_progress)
from rpg_world.upstream import historical_aeon_worker
from rpg_world.world import register_site_layout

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
        mapping = json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('exploration_worker.py')),'map',str(skill),'--source-root',str(args.source_root)]))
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
    cmd=[sys.executable,__file__,'--profile','exit','--database',str(args.database.resolve()),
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


def main():
    p=argparse.ArgumentParser(description=__doc__)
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

if __name__=='__main__': main()
