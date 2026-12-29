"""Opt-in historical loop/scheduler native replay against the canonical modules.

Routine tests exercise orchestration using synthetic fixtures only.
"""
import argparse
import collections
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from rpg_world.upstream import plan_source
from rpg_world.environment import Loop
from rpg_world.runtime import Scheduler
from rpg_world.state import backup,connect,digest,gameplay_digest,integrity,val,row,database_digest


def loop_checks(c,L):
    tests=[];results=[]
    site=L.init(c);integrity(c)
    parent=val(c,'select parent_location_id from locations where id=?',(site,))
    def count(t,run):return val(c,f'select count(*) from {t} where run=?',(run,))
    def run(name,**kwargs):return L.run(c,name,142,645,site,**kwargs)
    def check(name,condition):
        assert condition,name;tests.append(name)
    # Transaction rollback of an entire 12-stage cycle, deterministic replay and idempotence.
    h0=digest(c);c.execute('begin immediate')
    a=run('first',dc=12);trial=digest(c);c.rollback()
    check('whole-loop rollback restores exact logical database',digest(c)==h0)
    c.execute('begin immediate');b=run('first',dc=12);check('whole-loop replay is deterministic',a==b and digest(c)==trial);c.commit()
    check('correct reported coordinates verified on site',b['status']=='confirmed' and b['reported']==b['actual'] and b['check']['location']==site);results.append(b)
    h=digest(c);check('duplicate request is a no-op',run('first',dc=12)==b and digest(c)==h);c.commit()
    h=digest(c)
    try:run('first',dc=1)
    except ValueError:check('same ID with conflicting inputs refused',digest(c)==h)
    else:raise AssertionError('conflicting duplicate accepted')
    # Actual Loom failure, then retry exact original objective.
    c.execute('begin immediate');bad=run('second',skill=1,dc=12);c.commit();results.append(bad)
    check('failed check leaves existing objective pending',bad['status']=='challenge_failed' and val(c,'select status from explore_objectives where id=?',(bad['objective'],))=='pending')
    check('failed check creates no verification knowledge or learning',count('explore_learning','second')==0 and val(c,"select count(*) from explore_visits where run='second' and kind='verification'")==0)
    reports=val(c,'select count(*) from explore_reports')
    c.execute('begin immediate');corrected=L.retry(c,'second-retry',bad['objective'],dc=1);c.commit();results.append(corrected)
    check('retry resolves identical persisted objective without new report',corrected['objective']==bad['objective'] and val(c,'select count(*) from explore_reports')==reports)
    check('false map corrected by direct evidence',corrected['status']=='contradicted' and corrected['reported']!=corrected['actual'] and corrected['belief']['stance']=='rejects')
    check('negative source feedback lowers source value',corrected['source_value']<b['source_value'])
    h=digest(c);check('retry replay is a no-op',L.retry(c,'second-retry',bad['objective'],dc=1)==corrected and digest(c)==h);c.commit()
    c.execute('begin immediate');third=run('third',dc=1);c.commit();results.append(third)
    check('learned source value used by next transmission',third['previous_source_value']==corrected['source_value'] and third['report_confidence']<.25+.7*b['source_value'])
    check('positive source feedback raises source value',third['source_value']>corrected['source_value'])
    c.execute('begin immediate');blocked=run('blocked',close=True,dc=1);c.commit();results.append(blocked)
    check('access revalidated after journey planning',blocked['status']=='access_blocked' and count('explore_checks','blocked')==0 and count('explore_learning','blocked')==0)
    c.execute('begin immediate');reopened=L.retry(c,'reopened',blocked['objective'],dc=1);c.commit();results.append(reopened)
    check('blocked objective resumes when access restored',reopened['status']=='confirmed' and reopened['objective']==blocked['objective'])
    c.execute('begin immediate');deferred=run('deferred',rest=True);c.commit();results.append(deferred)
    check('Aevum can choose competing needs',deferred['status']=='deferred' and deferred['selected']=='rest' and count('explore_checks','deferred')==0)
    # Separate counters and actor knowledge do not leak on failed paths.
    h=digest(c);c.execute('begin immediate');private=run('private',target=2,dc=1);check('staff-only room access blocks source navigation',private['status']=='source_blocked');c.rollback();check('private access test rolled back',digest(c)==h)
    h=digest(c);c.execute('begin immediate');c.execute("update locations set notes=json_set(notes,'$.rooms[0].x',99) where id=?",(site,))
    try:run('stale',dc=1)
    except ValueError as e:check('stale layout is rejected',str(e).startswith('World layout changed'))
    else:raise AssertionError('stale layout accepted')
    c.rollback();check('layout mutation rollback exact',digest(c)==h)
    # No restaging of maps or truth for uninvolved actors.
    check('uninvolved actor no firsthand observations',val(c,'select count(*) from explore_visits where actor=140')==0)
    check('uninvolved actor no report evidence',val(c,'select count(*) from actor_evidence_access where actor_id=140 and evidence_id in (select id from claim_evidence where claim_id in (select claim from explore_reports))')==0)
    check('source and recipient physically return to parent location',all(val(c,'select current_location_id from actors where id=?',(a,))==parent for a in (142,645)))
    integrity(c);tests.append('SQLite integrity and foreign keys passed')
    final=digest(c);counts={t:val(c,f'select count(*) from {t}') for t in ['explore_runs','explore_stages','explore_rooms','explore_objects','explore_maps','explore_reports','explore_objectives','explore_checks','explore_learning','explore_visits']}
    remaining=[dict(r) for r in c.execute("select id,status from explore_objectives where status='pending'")]
    return dict(tests=tests,results=results,counts=counts,pending_objectives=remaining,digest=final,
                base='Expected historical fixture: caerness.db (older saved native campaign, not day-313 checkpoint)')


def scheduler_checks(c,S,original,original_runs):
    tests=[];results=[]
    def check(name,x):
        assert x,name;tests.append(name)
    S.install(c);check('Parent is exact previous checkpoint, not a rebuilt campaign',val(c,'select parent_checksum from sched_config')==original)
    for prefix,n in [('autonomous',22),('supply',20)]:
        for i in range(n):
            ident=f'{prefix}:{i}';h=digest(c)
            if prefix=='autonomous' and i in (0,2,6,11):
                c.execute('begin immediate');trial=S.step(c,ident);trial_digest=gameplay_digest(c,historical_scheduler=True);c.rollback()
                check(f'{ident}: complete action rollback restores exact logical database',digest(c)==h)
                c.execute('begin immediate');out=S.step(c,ident)
                check(f'{ident}: deterministic receipt replay',trial==out)
                check(f'{ident}: deterministic gameplay state replay (native audit times excluded)',gameplay_digest(c,historical_scheduler=True)==trial_digest)
                c.commit()
            else:
                c.execute('begin immediate');out=S.step(c,ident);c.commit()
            results.append(out)
            if prefix=='autonomous' and i in (0,6,11):
                h=digest(c);check(f'{ident}: duplicate is exact no-op',S.step(c,ident)==out and digest(c)==h);c.commit()
    check('Previous exploration receipts preserved byte-for-byte',all(val(c,'select result from explore_runs where id=?',(i,))==v for i,v in original_runs.items()))
    failed=[r for r in results if r['outcome']['status']=='challenge_failed']
    check('Actual unsuccessful verification retained objective',bool(failed))
    check('Scheduler retries original failed objective and closes it',all(val(c,'select status from explore_objectives where id=?',(r['outcome']['objective'],)) in ('confirmed','contradicted') for r in failed))
    created=[r for r in results if r['outcome']['status']=='objective_created']
    check('New scheduler-created survey objectives',len(created)>=2)
    for r in created:
        obj=r['outcome']['objective'];actor=r['outcome']['recipient'];check(f'Independent recipient resolves {obj}',any(t['actor']==actor and t['selected']==obj and t['outcome']['status'] in ('confirmed','contradicted') for t in results))
    meals=[r for r in results if r['selected']=='meal' and r['outcome']['status']=='completed']
    purchases=[s for r in meals for s in r['outcome']['chain'] if s['recipe']=='purchase']
    check('Purchase-and-prepare prerequisite chain executed',any([s['recipe'] for s in r['outcome']['chain']]==['purchase','prepare'] for r in meals))
    check('Each purchase settles native trade contract',all(s['native_contract'] and val(c,'select status from merchant_trade_contracts where id=?',(s['native_contract'],))=='fulfilled' for s in purchases))
    external=[s for s in purchases if s.get('external_supplier')]
    check('Scarcity extends to existing native market stock',bool(external) and all(s['external_supplier']['enterprise'] not in [v['enterprise'] for v in S.accounts(c).values()] for s in external))
    check('Meal operations conserve coin and consume one food each',all(r['outcome']['coin_conserved'] and r['outcome']['food_consumed']==1 for r in meals))
    check('Native family duty and One Sim perceptions recorded',val(c,'select count(*) from sched_perceptions')>=2)
    check('Native calendar crossed at least two midnights',val(c,'select count(*) from sched_clock_events')>=2 and S.sim.current_day(c)==S.clock(c)//48)
    check('All registered actors share clock',all(t==S.clock(c) for t, in c.execute('select observed_tick from sched_roster')))
    check('No learning for failed verification',all(not row(c,'select 1 from explore_learning where run=?',('scheduler:'+r['id'],)) for r in failed))
    check('One source learning record per completed objective',not c.execute('select objective,count(*) from explore_learning group by objective having count(*)>1').fetchall())
    check('One activity learning record per action',not c.execute('select action,count(*) from sched_learning group by action having count(*)>1').fetchall())
    S.check(c);tests.append('Database integrity, FK, time and memory hashes passed')
    final=digest(c)
    counts={t:val(c,'select count(*) from '+t) for t in ['sched_actions','sched_learning','sched_economy_journal','sched_perceptions','sched_clock_events','explore_runs','explore_stages','explore_objectives','explore_learning','merchant_trade_contracts']}
    summary=dict(tick=S.clock(c),day=S.sim.current_day(c),accounts=S.accounts(c),pending=[r[0] for r in c.execute("select id from explore_objectives where status='pending'")],actions_by_kind=collections.Counter(r['selected'].split(':')[0] for r in results),market_contracts=len(purchases),external_market_contracts=len(external),meal_chains=len(meals))
    return dict(parent_digest=original,final_digest=final,summary=summary,counts=counts,checks=tests,results=results)


def fresh_verify(profile,sources,db):
    module='rpg_world.environment' if profile=='loop' else 'rpg_world.runtime'
    return json.loads(subprocess.check_output([sys.executable,'-m',module,'--sources',str(sources),'--db',str(db),'verify'],
                                               cwd=ROOT,text=True))


def crash_scheduler(sources,db,factory=Scheduler):
    """Internal subprocess only: force death after one real uncommitted native action."""
    S=factory(sources)
    with closing(connect(db)) as c:
        before=digest(c);c.execute('begin immediate')
        S.step(c,'crash-probe')
        assert c.in_transaction and digest(c)!=before
        assert row(c,'select 1 from sched_actions where id=?',('crash-probe',))
        os._exit(77)


LOOP_SOURCES={
    'Caerness-*':'','Aevum-*':'src','Maxim-*':'src','popsim-*':'src',
    'loom-engine-*':'python','brileta-*':'','emergent-rpg-*':'src',
    'one-sim-*':'sim','age-of-scribes-*':'','Adventure-*':'',
    'autonomous_world-*':'','bakerrrr-*':'',
}


def source_manifest(profile,sources,provenance):
    patterns=dict(LOOP_SOURCES)
    if profile=='scheduler':patterns['questless-*']='src'
    elif profile!='loop':raise ValueError('Unknown replay profile')
    return [plan_source(sources,pattern,suffix,provenance)[1] for pattern,suffix in patterns.items()]


def run_replay(profile,sources,base,output,provenance):
    if not __debug__:raise RuntimeError('Assertions must be enabled')
    sources=Path(sources).resolve(strict=True)
    declared=source_manifest(profile,sources,provenance)
    start=time.perf_counter()
    base=base.resolve(strict=True);output=output.resolve();output.mkdir(parents=True,exist_ok=False)
    db=output/'world.db'
    # Verify the same source checkpoint is copied; never invoke runtime on the source.
    original=database_digest(base)
    (output/'source-manifest.json').write_text(json.dumps(dict(profile=profile,
        parent_digest=original,declared_sources=declared,verified=False),indent=2))
    backup(base,db)
    with closing(connect(db)) as c,c:
        assert digest(c)==original
        if profile=='loop':
            if row(c,"select 1 from sqlite_master where name='sched_config'"):
                raise ValueError('Historical loop requires a pre-scheduler checkpoint')
            if row(c,"select 1 from sqlite_master where name='explore_clock'"):
                raise ValueError('Historical loop requires a pre-exploration checkpoint')
            L=Loop(sources);out=loop_checks(c,L)
        else:
            if row(c,"select 1 from sqlite_master where name='sched_config'"):
                raise ValueError('Historical scheduler requires a pre-scheduler checkpoint')
            original_runs={r[0]:r[1] for r in c.execute('select id,result from explore_runs')}
            S=Scheduler(sources);out=scheduler_checks(c,S,original,original_runs)
    final=out['digest' if profile=='loop' else 'final_digest']
    fresh=fresh_verify(profile,sources,db)
    if profile=='loop':
        assert fresh['digest']==final
        out['tests'].append('fresh-process reload has exact logical database digest')
    else:
        def check(name,value):
            assert value,name;out['checks'].append(name)
        check('Fresh-process restore exact logical state digest',fresh['digest']==final)
        with tempfile.TemporaryDirectory() as tmp:
            crash=Path(tmp)/'crash.db';backup(db,crash)
            ret=subprocess.run([sys.executable,__file__,'--sources',str(sources),'--crash-child',str(crash)],cwd=ROOT)
            check('Process died before commit at deliberate crash point',ret.returncode==77)
            with closing(connect(crash)) as c:
                check('SQLite crash recovery restored exact checkpoint',digest(c)==final);S.check(c)
    assert database_digest(base)==original,'Source checkpoint changed during replay'
    out.update(seconds=round(time.perf_counter()-start,2),database_bytes=db.stat().st_size)
    (output/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k!='results'},indent=2))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',choices=('loop','scheduler'))
    p.add_argument('--sources',type=Path,required=True)
    p.add_argument('--base',type=Path)
    p.add_argument('--provenance',type=Path)
    p.add_argument('--output',type=Path)
    p.add_argument('--crash-child',type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    if not __debug__:p.error('Assertions must be enabled')
    if a.crash_child:
        if a.profile or a.base or a.output or a.provenance:p.error('Invalid internal crash invocation')
        return crash_scheduler(a.sources,a.crash_child)
    if not all((a.profile,a.base,a.output,a.provenance)):p.error('--profile, --base, --output and --provenance required')
    run_replay(a.profile,a.sources.resolve(strict=True),a.base,a.output,json.loads(a.provenance.read_text()))


if __name__=='__main__':main()
