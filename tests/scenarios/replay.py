"""Replay verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch, scenario_command
from tests.scenarios import scheduler_replay_digest
from rpg_world.state import assert_database_integrity
from rpg_world.state import backup
from tests.scenarios import database_digest
from rpg_world.characters import restore_memory, observe_memory_snapshot, actor_memory_record, persist_memory
from rpg_world.economy import dispatch_trade, native_cash, native_stock_quantity
from contextlib import closing
import os
import time
import argparse
import json
import sqlite3
import subprocess
import collections
import tempfile
from rpg_world.upstream import plan_source
from rpg_world.environment import Loop
from rpg_world.runtime import Scheduler
from rpg_world.state import connect, digest, dump, gameplay_digest, integrity, val, row, actor_location, exploration_time

# Atomic recovery
def actor_write(c,mode):
    from rpg_world.state import actor_mind, persist_actor_mind, exploration_time
    c.execute('begin immediate')
    _,tick=exploration_time(c)
    action=f'prepare-memory:{tick}:142'
    c.execute('insert into sched_actions values(?,?,?,?,null)',(action,142,tick,'{"kind":"prepare"}'))
    if mode=='crash1':os._exit(71)
    mind=actor_mind(c,142)
    mind['needs']['hunger']-=1
    persist_actor_mind(c,142,mind)
    blob,_=actor_memory_record(c,142)
    memory=json.loads(blob);memory['meal:142']='prepared'
    persist_memory(c,142,json.dumps(memory,sort_keys=True).encode())
    c.execute('update sched_actions set result=? where id=?',('{"status":"completed"}',action))
    if mode=='crash2':os._exit(72)
    c.commit()


def actor_snapshot(c):
    from rpg_world.state import actor_location, actor_mind, exploration_time
    day,tick=exploration_time(c)
    _,checksum=actor_memory_record(c,142)
    return dict(day=day,tick=tick,location=actor_location(c,142),mind=actor_mind(c,142),
                actions=c.execute('select id,result from sched_actions order by id').fetchall(),
                memory_hash=checksum,state_hash=digest(c),integrity=val(c,'pragma integrity_check'),
                fk=len(c.execute('pragma foreign_key_check').fetchall()))


def setup_trade(c,civilian,agriculture,merchant,simulation):
    day,_=exploration_time(c)
    assert day==simulation.current_day(c)
    loc=actor_location(c,142)
    assert actor_location(c,645)==loc
    seller=civilian.create_enterprise(c,'Integration grain supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=645)
    buyer=civilian.create_enterprise(c,'Integration grain buyer','merchant_house',location_id=loc,cash=16,owner_actor_id=142)
    stock=agriculture._stock_upsert(c,seller,loc,2,20,day)
    offer=merchant.create_trade_offer(c,seller,stock,20,2)
    return seller,buyer,offer


def trade_action(c,simulation,ids):
    day,tick=exploration_time(c)
    assert day==simulation.current_day(c)
    seller,buyer,offer=ids
    assert val(c,"select seller_enterprise_id from merchant_trade_offers where id=?",(offer,))==seller
    for actor,enterprise in ((645,seller),(142,buyer)):
        owner,location=row(c,'select owner_actor_id,location_id from civilian_enterprises where id=?',(enterprise,))
        assert owner==actor and location==actor_location(c,actor)
    assert actor_location(c,142)==actor_location(c,645)
    return f'purchase:{tick}:142',tick


def trade_write(c,mode,simulation,merchant,NAc,Valence,out,ids):
    c.execute('begin immediate')
    action,tick=trade_action(c,simulation,ids)
    _,buyer,offer=ids
    prior=actor_memory_record(c,142)
    c.execute('insert into sched_actions values(?,?,?,?,null)',
              (action,142,tick,dump(dict(selected='purchase',buyer=buyer,offer=offer,quantity=2))))
    cid=dispatch_trade(c,merchant,buyer,offer,2,require_local=True)
    if mode=='trade':os._exit(71)
    n=restore_memory(NAc,prior,out/'input.json')
    signature=f'purchase:{cid}'
    path=out/'output.json'
    v=observe_memory_snapshot(n,path,tick*1800,event_type='trade',signature=signature,
                              outcome='fulfilled',valence=Valence.POSITIVE,delay=1.).predicted_value
    h=persist_memory(c,142,path.read_bytes())
    c.execute('insert into sched_learning values(?,?,?,?,?)',(action,142,signature,v,h))
    c.execute('update sched_actions set result=? where id=?',
              (dump(dict(status='completed',contract=cid,expectation=v)),action))
    if mode=='memory':os._exit(72)
    c.commit()


def trade_snapshot(c,simulation,ids):
    action,tick=trade_action(c,simulation,ids)
    a,b,o=ids
    _,h=actor_memory_record(c,142)
    result=row(c,'select result from sched_actions where id=?',(action,))
    learning=row(c,'select signature,prediction,memory_hash from sched_learning where action=?',(action,))
    return dict(day=tick//48,tick=tick,cash=[native_cash(c,x) for x in (a,b)],
        stock=[native_stock_quantity(c,x,2) for x in (a,b)],
        contracts=val(c,'select count(*) from merchant_trade_contracts where offer_id=?',(o,)),
        action=json.loads(result[0]) if result else None,
        learning=list(learning) if learning else None,
        state_hash=digest(c),memory_hash=h,integrity=val(c,'pragma integrity_check'),
        fk=len(c.execute('pragma foreign_key_check').fetchall()))


def verify_atomic(args):
    """Two-stage process-crash and duplicate native action probes."""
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
                with closing(db.connect()) as c:trade_write(c,args.child_mode,simulation,merchant,NAc,Valence,out,args.trade_ids)
            else:
                with closing(sqlite3.connect(dest)) as c:actor_write(c,args.child_mode)
            return 0
        started=time.monotonic()
        out.mkdir(parents=True,exist_ok=False);backup(args.base,dest)
        if native:
            with closing(db.connect()) as c,c:
                c.execute('begin immediate');ids=setup_trade(c,civilian,agriculture,merchant,simulation)
            def snapshot():
                with closing(db.connect()) as c:return trade_snapshot(c,simulation,ids)
            modes=('trade','memory','commit','commit')
        else:
            def snapshot():
                with closing(sqlite3.connect(dest.resolve().as_uri()+'?mode=ro',uri=True)) as c:return actor_snapshot(c)
            modes=('crash1','crash2','commit','commit')
        base=snapshot();cases=[]
        common=[*scenario_command('verify_recovery'),args.profile,'--base',str(args.base.resolve()),'--output',str(out)]
        for source in args.source:common.extend(['--source',str(source.resolve())])
        if native:common.extend(['--trade-ids',*map(str,ids)])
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
            assert committed['contracts']==1 and committed['action']['status']=='completed'
            signature,prediction,checksum=committed['learning']
            assert signature==f"purchase:{committed['action']['contract']}"
            assert abs(prediction-.57)<1e-9 and checksum==committed['memory_hash']
            assert checksum!=base['memory_hash']
        else:
            assert len(committed['actions'])==1 and json.loads(committed['actions'][0][1])['status']=='completed'
            assert committed['mind']['needs']['hunger']==base['mind']['needs']['hunger']-1
            assert committed['memory_hash']!=base['memory_hash']
        assert cases[3]['exit']!=0 and cases[3]['state']==committed
        assert all(x['state']['integrity']=='ok' and x['state']['fk']==0 for x in cases)
        result=dict(baseline=base,cases=cases)
        if native:
            with closing(db.connect()) as c:
                blob,h=actor_memory_record(c,142)
                n=restore_memory(NAc,(blob,h),out/'restored.json')
                assert abs(n.get_links_for_event(signature)[0].predicted_value-.57)<1e-9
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
    p = argparse.ArgumentParser(description='Atomic recovery verification using disposable database copies.')
    p.add_argument('profile', choices=['actor-atomic', 'native-atomic'])
    for name in ('base', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--source',type=Path,action='append',default=[],help='Trusted upstream import directory')
    p.add_argument('--child-mode',choices=['crash1','crash2','trade','memory','commit'],help=argparse.SUPPRESS)
    p.add_argument('--trade-ids',type=int,nargs=3,help=argparse.SUPPRESS)
    args = p.parse_args()
    if sys.flags.optimize:p.error('Assertions must be enabled')
    if args.profile=='native-atomic' and not args.source:p.error('--source required')
    allowed=('trade','memory','commit') if args.profile=='native-atomic' else ('crash1','crash2','commit')
    if args.child_mode and args.child_mode not in allowed:p.error('Wrong child mode for profile')
    if bool(args.trade_ids)!=bool(args.child_mode and args.profile=='native-atomic'):
        p.error('Trade IDs are required only for a native trade child')
    return verify_atomic(args)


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
    tests=[]
    def check(name,x):
        assert x,name;tests.append(name)
    S.install(c);check('Parent is exact previous checkpoint, not a rebuilt campaign',val(c,'select parent_checksum from sched_config')==original)
    # Qualify elapsed world time, not a fixed number of isolated actors.
    # Three days includes at least two native calendar crossings regardless
    # of how many activities are open, interrupted or settled at a frontier.
    opening=S.clock(c)
    previous=dict(c.execute('select id,result from sched_actions'))
    for offset in range(3*48):
        tick=opening+offset
        assert S.clock(c)==tick, f'Frontier {tick}: opening clock mismatch'
        if offset in (0,2,47,48,95):
            h=digest(c);c.execute('begin immediate');S.simulate_tick(c)
            trial=scheduler_replay_digest(c);c.rollback()
            check(f'Frontier {tick}: rollback restores exact logical database',digest(c)==h)
            c.execute('begin immediate');S.simulate_tick(c)
            check(f'Frontier {tick}: deterministic receipts and gameplay replay (native audit times excluded)',scheduler_replay_digest(c)==trial)
        else:
            c.execute('begin immediate');S.simulate_tick(c)
        assert S.clock(c)==tick+1, f'Frontier {tick}: expected exactly one tick'
        c.commit()
    check('Three days advanced in one-tick concurrent transactions',S.clock(c)==opening+3*48)
    results=[json.loads(r[0]) for r in c.execute(
        'select result from sched_actions where result is not null and tick_before>=? order by tick_before,id',(opening,))]
    check('Previously completed scheduler receipts preserved',all(val(c,'select result from sched_actions where id=?',(i,))==v
        for i,v in previous.items() if v is not None))
    check('Concurrent campaign completed real activities',bool(results))
    h=digest(c)
    check('Reading completed receipts is an exact no-op',all(S.action_receipt(c,r['id'])==r for r in results) and digest(c)==h)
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
    """Internal subprocess only: force death after one real uncommitted world frontier."""
    S=factory(sources)
    with closing(connect(db)) as c:
        before=digest(c);tick=S.clock(c);c.execute('begin immediate')
        S.simulate_tick(c)
        assert c.in_transaction and S.clock(c)==tick+1 and digest(c)!=before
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
    from rpg_world.characters import learn_memory_snapshot
    from rpg_world.runtime import selected_plan_step
    from rpg_world.state import backup, sha
    from tests.scenarios import record_integration_receipt, persist_checkpoint_payload, checkpoint_payload
    import sys,os,json,sqlite3,hashlib,tempfile,subprocess
    from pathlib import Path
    import argparse
    parser=argparse.ArgumentParser(description="Goal execution and rollback regression")
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--fixture",type=Path,required=True)
    parser.add_argument("--child",type=Path)
    parser.add_argument("--crash",action="store_true")
    a=parser.parse_args()
    r=a.source_root.resolve(strict=True)
    p=a.output.resolve()
    fixture=a.fixture.resolve(strict=True)
    child_args=["--source-root",str(r),"--output",str(p),"--fixture",str(fixture)]
    if a.child is None:p.mkdir(parents=True,exist_ok=False)

    sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
    from engine import db,simulation,health,agriculture
    from maxim.decisions.nac import NAc,Valence
    from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
    from popsim.people import new_person,goal

    def cycle(dest,crash=False):
     os.environ['CAERNESS_DB_PATH']=str(dest)
     with db.connect() as c:
      c.execute('begin immediate');d=simulation.current_day(c);s=checkpoint_payload(c);blob,h=actor_memory_record(c,142)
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
      t=json.loads(blob)["saved_at"]+1
      learn,blob=learn_memory_snapshot(NAc,(blob,h),clock=t,signature='meal:142',outcome='prepared',valence=Valence.POSITIVE)
      result=dict(day=d,condition=person['condition'],stock=stock(buyer),supplier_stock=stock(seller),cash=[cash(seller),cash(buyer)],learning=learn,goal_satisfied=person['condition']['nourishment']>=70,elapsed_local_ticks=2)
      s['goal_execution']=result;persist_memory(c,142,blob);persist_checkpoint_payload(c,s);c.commit();return True

    def inspect(dest):
     with sqlite3.connect(dest) as c:
      d=simulation.current_day(c);s=checkpoint_payload(c);b,h=actor_memory_record(c,142);assert_database_integrity(c);seller,buyer,_=s['trade_fixture'];return dict(day=d,result=s.get('goal_execution'),stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall(),receipts=c.execute('select * from integration_receipts order by 1').fetchall(),memory_hash=h)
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
    for k in ['day','result','stock','receipts','memory_hash']:assert out['continuous'][k]==out['recovered'][k],k
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

if __name__ == "__main__":
    dispatch({
        'verify_recovery': lambda: sys.exit(verify_recovery_main()),
        'recovered_replay': recovered_replay_main,
        'goal_replay': goal_replay_main,
    })
