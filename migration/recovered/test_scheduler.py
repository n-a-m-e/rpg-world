import argparse,collections,json,os,re,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
from scheduler import Scheduler
from loop import backup,connect,digest,dump,val,row,sha

def gameplay_digest(c):
    # These native audit fields record actual wall-clock write time, not game time.
    # Preserve them in the database; only ignore these exact columns for replay comparison.
    prefixes=('INSERT INTO "enterprise_accounts" VALUES(', 'INSERT INTO "events" VALUES(', 'INSERT INTO "world_state" VALUES(', 'INSERT INTO "process_execution_log" VALUES(')
    lines=[]
    for st in c.iterdump():
        if st.startswith(prefixes):
            st=re.sub(r",'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}'\);$"," ,'AUDIT_TIME');",st)
        lines.append(st)
    return sha('\n'.join(lines))

def main():
    p=argparse.ArgumentParser();p.add_argument('--sources',required=True);p.add_argument('--base',required=True);p.add_argument('--db',required=True);p.add_argument('--results',required=True);a=p.parse_args()
    start=time.perf_counter();S=Scheduler(a.sources);backup(a.base,a.db)
    results=[];tests=[]
    def check(name,x):
        assert x,name;tests.append(name)
    with connect(a.base) as base:
        original=digest(base);original_runs={r[0]:r[1] for r in base.execute('select id,result from explore_runs')}
    with connect(a.db) as c:
        S.install(c);check('Parent is exact previous checkpoint, not a rebuilt campaign',val(c,'select parent_checksum from sched_config')==original)
        for prefix,n in [('autonomous',22),('supply',20)]:
            for i in range(n):
                ident=f'{prefix}:{i}';h=digest(c)
                if prefix=='autonomous' and i in (0,2,6,11):
                    c.execute('begin immediate');trial=S.step(c,ident);trial_digest=gameplay_digest(c);c.rollback()
                    check(f'{ident}: complete action rollback restores exact logical database',digest(c)==h)
                    c.execute('begin immediate');out=S.step(c,ident)
                    check(f'{ident}: deterministic receipt replay',trial==out)
                    check(f'{ident}: deterministic gameplay state replay (native audit times excluded)',gameplay_digest(c)==trial_digest)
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
    # Verify through a fresh process using the delivered CLI.
    cli=Path(__file__).with_name('scheduler.py')
    fresh=json.loads(subprocess.check_output([sys.executable,str(cli),'--sources',a.sources,'--db',a.db,'verify'],text=True))
    check('Fresh-process restore exact logical state digest',fresh['digest']==final)
    # Forced process death after a complete uncommitted action; verify journal recovery.
    with tempfile.TemporaryDirectory() as tmp:
        crash=Path(tmp)/'crash.db';backup(a.db,crash)
        code="""import os,sys;from scheduler import Scheduler;from loop import connect;S=Scheduler(sys.argv[1]);c=connect(sys.argv[2]);c.execute('begin immediate');S.step(c,'crash-probe');os._exit(77)"""
        env=os.environ.copy();env['PYTHONPATH']=str(Path(__file__).parent)+os.pathsep+env.get('PYTHONPATH','')
        ret=subprocess.run([sys.executable,'-c',code,a.sources,str(crash)],env=env)
        check('Process died before commit at deliberate crash point',ret.returncode==77)
        with connect(crash) as c:check('SQLite crash recovery restored exact checkpoint',digest(c)==final);S.check(c)
    out=dict(parent_digest=original,final_digest=final,summary=summary,counts=counts,checks=tests,results=results,seconds=round(time.perf_counter()-start,2),database_bytes=Path(a.db).stat().st_size)
    Path(a.results).write_text(json.dumps(out,indent=2))
    print(json.dumps({k:v for k,v in out.items() if k!='results'},indent=2))
if __name__=='__main__':main()
