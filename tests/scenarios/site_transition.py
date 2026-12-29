"""Historical cross-entry and rejoin recovery profiles; trusted fixtures only."""
import argparse
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rpg_world.state import (backup, digest, sha, has_integration_receipt,
    record_integration_receipt, persist_checkpoint_payload, verify_projection_registry)


from rpg_world.environment import verified_public_room_mask as layout_mask,validate_navigation_path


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


def main():
    p=argparse.ArgumentParser(description=__doc__)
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
    cmd=[sys.executable,__file__,*sys.argv[1:],'--worker',str(recovered)]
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

if __name__=='__main__': main()
