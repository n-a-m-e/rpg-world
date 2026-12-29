"""Replay verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command, scenario_path, exploration_command
import sys as _sys
from pathlib import Path as _Path
from rpg_world.state import backup, sha, checkpoint_snapshot, record_integration_receipt, persist_checkpoint_payload, verify_checkpoint, database_digest
from rpg_world.characters import restore_memory,observe_result
from rpg_world.economy import dispatch_trade
from contextlib import closing
import os
import time
import argparse
import hashlib
import json
import sqlite3
import subprocess
import collections
import tempfile
from rpg_world.upstream import plan_source
from rpg_world.environment import Loop
from rpg_world.runtime import Scheduler
from rpg_world.state import connect, digest, gameplay_digest, integrity, val, row

# Verify recovery
def replay_file_digest(path, trailing_newline=False):
    return database_digest(path,trailing_newline=trailing_newline)


def copy_db(source, target):
    backup(source, target)


def verify(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    db = out / 'recovered.db'
    legacy_init = args.profile in ('feed', 'feedback')
    reserve = args.profile == 'reserve'
    def hash_db(path):
        return replay_file_digest(path, reserve)
    def run(path, *extra, expected=0):
        result = subprocess.run([sys.executable, str(args.runner.resolve()), str(path), *extra], cwd=out)
        if result.returncode != expected:
            raise RuntimeError(f'Expected exit {expected}, got {result.returncode}')
    reference = args.reference
    if args.profile == 'feedback':
        reference = out / 'continuous.db'
        run(reference, 'init')
    if reference is None:
        raise ValueError('Reference database required for this profile')
    before = hash_db(args.base)
    if not legacy_init:
        copy_db(args.base, db)
    run(db, *(['init', 'crash'] if legacy_init else ['crash']), expected=76 if reserve else 77)
    rollback = hash_db(db) == before
    assert rollback, 'rollback differs from base'
    run(db)
    after = hash_db(db)
    same = after == hash_db(reference)
    run(db)
    duplicate = hash_db(db) == after
    result = dict(rollback=rollback, full_sql_equal=same, duplicate=duplicate, hash_a=hash_db(reference), hash_b=after)
    if args.profile in ('306', '307'):
        assert same and duplicate
        if args.restore is None:
            raise ValueError('Restore runner required')
        subprocess.run([sys.executable, str(args.restore.resolve()), str(db)], cwd=out, check=True)
        result['restoration'] = json.loads(args.restore_json.read_text())
    if reserve:
        assert duplicate
    (out / 'verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    # Older probes merely reported some mismatches; never qualify those as passes.
    return 0 if same and duplicate else 1


def checkpoint_write(c,mode):
    c.execute('begin immediate')
    record_integration_receipt(c,'test:294',294,'validated checkpoint')
    if mode=='crash1':os._exit(71)
    s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])
    s['receipt']='test:294'
    persist_checkpoint_payload(c,s,checkpoint_id=1)
    if mode=='crash2':os._exit(72)
    c.commit()


def setup_trade(c,civilian,agriculture,merchant):
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    s=json.loads(raw);loc=s['location']
    seller=civilian.create_enterprise(c,'Integration grain supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=645)
    buyer=civilian.create_enterprise(c,'Integration grain buyer','merchant_house',location_id=loc,cash=16,owner_actor_id=142)
    stock=agriculture._stock_upsert(c,seller,loc,2,20,d)
    offer=merchant.create_trade_offer(c,seller,stock,20,2)
    s['trade_fixture']=[seller,buyer,offer]
    persist_checkpoint_payload(c,s,checkpoint_id=1)


def trade_write(c,mode,simulation,merchant,NAc,Valence,out):
    c.execute('begin immediate')
    d,s,blob=verify_checkpoint(c,simulation.current_day(c))
    _,buyer,offer=s['trade_fixture']
    record_integration_receipt(c,'purchase:294',d,'purchase')
    cid=dispatch_trade(c,merchant,buyer,offer,2,require_fulfilled=False)
    if mode=='trade':os._exit(71)
    n=restore_memory(NAc,(blob,sha(blob)),out/'input.json')
    v=observe_result(n,'purchase:294','fulfilled',Valence.POSITIVE).predicted_value
    n.save(str(out/'output.json'),overwrite=True)
    blob=(out/'output.json').read_bytes()
    s['purchase']={'contract':cid,'expectation':v}
    persist_checkpoint_payload(c,s,memory=blob,checkpoint_id=1)
    if mode=='memory':os._exit(72)
    c.commit()


def trade_snapshot(c,simulation):
    d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone()
    assert d==simulation.current_day(c) and sha(blob)==h
    a,b,o=json.loads(raw)['trade_fixture']
    # Historical snapshot used coalesce on empty stock rows.
    stock=[c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0] for x in (a,b)]
    return dict(day=d,cash=[c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0] for x in (a,b)],stock=stock,
        contracts=c.execute('select count(*) from merchant_trade_contracts where offer_id=?',(o,)).fetchone()[0],
        receipts=c.execute("select count(*) from integration_receipts where event_key='purchase:294'").fetchone()[0],
        payload_hash=sha(raw),memory_hash=h,integrity=c.execute('pragma integrity_check').fetchone()[0],
        fk=len(c.execute('pragma foreign_key_check').fetchall()))


def verify_atomic(args):
    """Historical two-stage process-crash and duplicate-key probes."""
    out=args.output.resolve();dest=out/'world.db';native=args.profile=='native-atomic'
    previous=os.environ.get('CAERNESS_DB_PATH')
    if native:
        sys.path[:0]=[str(x.resolve(strict=True)) for x in args.source]
        from engine import db,simulation,merchant,civilian,agriculture
        from maxim.decisions.nac import NAc,Valence
        os.environ['CAERNESS_DB_PATH']=str(dest)
    try:
        if args.child_mode:
            assert dest.is_file()
            if native:
                with closing(db.connect()) as c:trade_write(c,args.child_mode,simulation,merchant,NAc,Valence,out)
            else:
                with closing(sqlite3.connect(dest)) as c:checkpoint_write(c,args.child_mode)
            return 0
        started=time.monotonic()
        out.mkdir(parents=True,exist_ok=False);backup(args.base,dest)
        if native:
            with closing(db.connect()) as c,c:
                c.execute('begin immediate');setup_trade(c,civilian,agriculture,merchant)
            def snapshot():
                with closing(db.connect()) as c:return trade_snapshot(c,simulation)
            modes=('trade','memory','commit','commit')
        else:
            with closing(sqlite3.connect(dest)) as c,c:
                c.execute('create table integration_receipts(event_key text primary key, day integer not null, result text not null)')
            def snapshot():
                with closing(sqlite3.connect(dest.resolve().as_uri()+'?mode=ro',uri=True)) as c:return checkpoint_snapshot(c,142)
            modes=('crash1','crash2','commit','commit')
        base=snapshot();cases=[]
        common=[*scenario_command('verify_recovery'),args.profile,'--base',str(args.base.resolve()),'--output',str(out)]
        for source in args.source:common.extend(['--source',str(source.resolve())])
        for mode in modes:
            ret=subprocess.run([*common,'--child-mode',mode],capture_output=True,text=True)
            state=snapshot()
            case=dict(mode=mode,exit=ret.returncode,state=state)
            if native:case['stderr']=ret.stderr
            cases.append(case);print(mode,ret.returncode,state,flush=True)
        assert [x['exit'] for x in cases[:3]]==[71,72,0]
        assert cases[0]['state']==cases[1]['state']==base
        committed=cases[2]['state']
        if native:
            assert committed['cash']==[4,12] and committed['stock']==[18,2]
            assert committed['contracts']==1 and committed['receipts']==1
        else:assert committed['receipt']==1
        assert cases[3]['exit']!=0 and cases[3]['state']==committed
        assert all(x['state']['integrity']=='ok' and x['state']['fk']==0 for x in cases)
        result=dict(baseline=base,cases=cases)
        if native:
            with closing(db.connect()) as c:
                _,_,blob=verify_checkpoint(c,simulation.current_day(c))
                n=restore_memory(NAc,(blob,sha(blob)),out/'restored.json')
                assert abs(n.get_links_for_event('purchase:294')[0].predicted_value-.57)<1e-9
            result['reload']=True
        else:
            import resource
            result.update(seconds=time.monotonic()-started,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        (out/'results.json').write_text(json.dumps(result,indent=2))
        return 0
    finally:
        if native:
            if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
            else:os.environ['CAERNESS_DB_PATH']=previous


def verify_recovery_main():
    p = argparse.ArgumentParser(description='Shared historical recovery verification; only use trusted runners and fixtures.')
    p.add_argument('profile', choices=['feed', 'feedback', '306', '307', 'reserve', 'checkpoint-atomic', 'native-atomic'])
    for name in ('base', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('reference', 'restore', 'restore-json', 'runner'):
        p.add_argument('--' + name, type=Path)
    p.add_argument('--source',type=Path,action='append',default=[],help='Trusted upstream import directory')
    p.add_argument('--child-mode',choices=['crash1','crash2','trade','memory','commit'],help=argparse.SUPPRESS)
    args = p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if args.profile in ('checkpoint-atomic','native-atomic'):
        if args.profile=='native-atomic' and not args.source:p.error('--source required')
        allowed=('trade','memory','commit') if args.profile=='native-atomic' else ('crash1','crash2','commit')
        if args.child_mode and args.child_mode not in allowed:p.error('Wrong child mode for profile')
        return verify_atomic(args)
    if args.child_mode:p.error('Atomic profile required')
    if args.runner is None:p.error('--runner required')
    if args.profile in ('306', '307') and (args.restore is None or args.restore_json is None):
        p.error('restore and restore-json required')
    return verify(args)

# Recovered replay
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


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
            ret=subprocess.run([*scenario_command('recovered_replay'),'--sources',str(sources),'--crash-child',str(crash)],cwd=ROOT)
            check('Process died before commit at deliberate crash point',ret.returncode==77)
            with closing(connect(crash)) as c:
                check('SQLite crash recovery restored exact checkpoint',digest(c)==final);S.check(c)
    assert database_digest(base)==original,'Source checkpoint changed during replay'
    out.update(seconds=round(time.perf_counter()-start,2),database_bytes=db.stat().st_size)
    (output/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps({k:v for k,v in out.items() if k!='results'},indent=2))
    return out


def recovered_replay_main():
    p=argparse.ArgumentParser(description='Opt-in historical loop/scheduler native replay against the canonical modules.\n\nRoutine tests exercise orchestration using synthetic fixtures only.')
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

# Goal replay
def goal_replay_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.characters import learn_checkpoint_memory
    from rpg_world.runtime import selected_plan_step
    from rpg_world.state import record_integration_receipt, persist_checkpoint_payload, backup, sha, verify_checkpoint
    import sys,os,json,sqlite3,hashlib,tempfile,subprocess
    from pathlib import Path
    import argparse
    parser=argparse.ArgumentParser(description="Goal execution and rollback regression")
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--fixture",type=Path,required=True)
    parser.add_argument("--profile",choices=["deterministic","historical"],default="deterministic")
    parser.add_argument("--child",type=Path)
    parser.add_argument("--crash",action="store_true")
    a=parser.parse_args()
    r=a.source_root.resolve(strict=True)
    p=a.output.resolve()
    fixture=a.fixture.resolve(strict=True)
    profile=a.profile
    child_args=["--source-root",str(r),"--output",str(p),"--fixture",str(fixture),"--profile",profile]
    if a.child is None:p.mkdir(parents=True,exist_ok=False)

    sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
    from engine import db,simulation,health,agriculture
    from maxim.decisions.nac import NAc,Valence
    from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
    from popsim.people import new_person,goal

    def cycle(dest,crash=False):
     os.environ['CAERNESS_DB_PATH']=str(dest)
     with db.connect() as c:
      c.execute('begin immediate');d,s,blob=verify_checkpoint(c,simulation.current_day(c))
      seller,buyer,_=s['trade_fixture'];stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
      cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
      person=new_person('142');person['condition'].update(s.get('goal_execution',s['meal'])['condition']);person['condition']['health']=round(health.build_health_packet(c,142)['functional_capacity'])
      if person['condition']['nourishment']>=70:return False
      vals={'cash':cash(buyer),'food':stock(buyer),'raw':0,'position':'bakery','shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False}
      v=PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
      state=selected_plan_step(BoundedPlanner(),v,initial,expand,expected_recipe='prepare',budget=3)
      record_integration_receipt(c,'goal:301:142:2',d,'prepare');agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']
      if crash:os._exit(73)
      person['condition'].update({k:state[k] for k in person['condition'] if k in state})
      t=json.loads(blob)["saved_at"]+1 if profile=="deterministic" else None
      learn,blob=learn_checkpoint_memory(NAc,blob,clock=t,signature='meal:142',outcome='prepared',valence=Valence.POSITIVE)
      result=dict(day=d,condition=person['condition'],stock=stock(buyer),supplier_stock=stock(seller),cash=[cash(seller),cash(buyer)],learning=learn,goal_satisfied=person['condition']['nourishment']>=70,elapsed_local_ticks=2)
      s['goal_execution']=result;persist_checkpoint_payload(c,s,memory=blob,checkpoint_id=1);c.commit();return True

    def inspect(dest):
     with sqlite3.connect(dest) as c:
      d,raw,b,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert sha(b)==h;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();s=json.loads(raw);seller,buyer,_=s['trade_fixture'];return dict(day=d,result=s.get('goal_execution'),stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall(),receipts=c.execute('select * from integration_receipts order by 1').fetchall(),memory_hash=h)
    if a.child is not None:cycle(a.child,a.crash);sys.exit(0)
    out={}
    for mode in ['continuous','recovered']:
     dest=p/(mode+'.db');dest.unlink(missing_ok=True)
     backup(fixture, dest)
     before=inspect(dest)
     if mode=='recovered':
      x=subprocess.run([*scenario_command('goal_replay'),*child_args,"--child",str(dest),"--crash"]);assert x.returncode==73;assert inspect(dest)==before
      subprocess.run([*scenario_command('goal_replay'),*child_args,"--child",str(dest)],check=True)
     else:assert cycle(dest)
     after=inspect(dest);assert after['result']['goal_satisfied'];assert not cycle(dest);assert inspect(dest)==after;out[mode]=after
    # Maxim serialisation can contain timestamps; compare semantic result and world records separately.
    for k in ['day','result','stock','receipts']+(['memory_hash'] if profile=='deterministic' else []):assert out['continuous'][k]==out['recovered'][k],k
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

if __name__ == "__main__":
    dispatch({
        'verify_recovery': lambda: sys.exit(verify_recovery_main()),
        'recovered_replay': recovered_replay_main,
        'goal_replay': goal_replay_main,
    })
