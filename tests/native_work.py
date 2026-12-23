"""Opt-in native work/production, settlement, expiry and recovery verification.

Run via python -m tests.native_work, separately from routine unit discovery.
"""
from __future__ import annotations
import collections,json,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
from rpg_world.state import backup,connect,digest,val,row,gameplay_digest
from rpg_world.economy import WorkScheduler
from tests.native_replay import verify_on_copies

def run_checks(a):
    s=WorkScheduler(a.sources);tests=[];start=time.perf_counter();cli=[sys.executable,'-m','rpg_world.economy']
    def check(name,value):
        assert value,name;tests.append(name);print('PASS',name,flush=True)
    with connect(a.base) as c:
        parent=digest(c);receipts=dict(c.execute('select id,result from sched_actions'));exploration=dict(c.execute('select id,result from explore_runs'))
        initial_coins=val(c,'select sum(cash) from civilian_enterprises where id in (87,105,106)')
        initial_food=val(c,'select sum(quantity) from commercial_stock where enterprise_id in (87,105,106) and good_id=2')
    with connect(a.db) as c:
        s.check(c);summary=s.summary(c);final=digest(c)
        all_results=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'work:%' order by tick_before,id")]
        jobs=summary['jobs'];contract_count=len(summary['contracts'])
        check('Continues exact logical parent checkpoint',summary['parent']==parent)
        check('Previous 42 scheduler and exploration receipts unchanged',all(val(c,'select result from sched_actions where id=?',(k,))==v for k,v in receipts.items()) and all(val(c,'select result from explore_runs where id=?',(k,))==v for k,v in exploration.items()))
        check('84 new autonomous actions on the same clock',len(all_results)==84 and summary['tick']==all_results[-1]['tick_after'] and all(x['tick_after']==y['tick_before'] for x,y in zip(all_results,all_results[1:])))
        check('All four actual contracts fulfilled and escrow empty',contract_count==4 and all(j['status']=='fulfilled' for j in jobs) and summary['escrow']==0)
        check('Native craft consumes eight input units and produces exactly eight output units',val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id in (select order_id from work_jobs)')==8==val(c,'select sum(quantity) from craft_output_lots where order_id in (select order_id from work_jobs)') and summary['raw_remaining']==0)
        check('Native workers are the actual scheduled actors',all(row(c,'select 1 from craft_site_workers where actor_id=? and production_site_id=(select production_site_id from craft_production_orders where id=?)',(j['actor'],j['order_id'])) for j in jobs))
        check('Every native order starts before it completes',all(val(c,'select completed_day>started_day from craft_production_orders where id=?',(j['order_id'],)) for j in jobs))
        check('Each funded contract has matched native escrow and wage transfers',all(val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='escrow_funded' and json_extract(metadata_json,'$.questless_contract')=?",(j['contract'],))==4==val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(j['contract'],)) for j in jobs))
        check('Both NPCs independently selected paid work',set(j['actor'] for j in jobs)=={142,645})
        deliveries=[r for r in all_results if r['selected'].startswith('work:deliver:') and r['outcome']['status']=='completed']
        meals=[r for r in all_results if r['selected']=='meal' and r['outcome']['status']=='completed']
        def linked(r):
            return [m for m in meals if m['actor']==r['actor'] and m['tick_before']>=r['tick_after'] and m['outcome']['before'][str(r['actor'])]['cash']==r['outcome']['after']['cash'] and any(z['recipe']=='purchase' for z in m['outcome']['chain'])]
        check('Each completed wage leads to subsequent native purchase/meal chain',all(linked(r) for r in deliveries))
        check('Native purchases settle and never sell reserved work inventory',all(val(c,'select status from merchant_trade_contracts where id=?',(z['native_contract'],))=='fulfilled' and (not z.get('external_supplier') or z['external_supplier']['enterprise'] not in [r[0] for r in c.execute('select enterprise from work_sites')]) for m in meals for z in m['outcome']['chain'] if z['recipe']=='purchase'))
        check('No coin created or destroyed in integrated local economy',val(c,'select sum(cash) from civilian_enterprises where id in (87,105,106,107,108,109)')==initial_coins)
        check('Only actual meals reduce integrated grain quantity',abs(val(c,'select sum(quantity) from commercial_stock where enterprise_id in (87,105,106,107,108,109) and good_id in (2,12)')-(initial_food-len(meals)))<1e-8)
        check('Maxim learning re-enters later work decisions',val(c,"select count(*) from sched_learning where signature='work:paid_shift'")==4 and val(c,"select count(*) from sched_actions where decision like '%learned_work_preference%'")>=2)
        check('No duplicate contract after input exhaustion',len(jobs)==4 and not s.board(c).live())
        check('Common clock and native database integrity remain valid',summary['day']==summary['tick']//48 and all(t==summary['tick'] for t, in c.execute('select observed_tick from sched_roster')))
        # Idempotency of both production start and fulfillment on the final checkpoint.
        for ident in ['work:0','work:2','work:20','work:28']:
            previous=val(c,'select result from sched_actions where id=?',(ident,))
            check(ident+' exact no-op retry',s.step(c,ident)==json.loads(previous) and digest(c)==final)
        c.commit()
        check('Prior continuation has not been overwritten',digest(c)==final)
    fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True))
    check('Fresh process restores exact canonical digest',fresh['digest']==final)
    for name,module in (('scheduler.py','rpg_world.runtime'),('loop.py','rpg_world.environment')):
        cmd=[sys.executable,'-m',module,'--sources',a.sources,'--db',a.db,'run']
        cmd+=['--count','1','--prefix','bypass'] if name=='scheduler.py' else ['bypass']
        ret=subprocess.run(cmd,capture_output=True,text=True)
        with connect(a.db) as c:check('Obsolete '+name+' CLI refuses to mutate current campaign',ret.returncode==2 and digest(c)==final)
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'trial.db';backup(a.base,db)
        with connect(db) as c:
            s.install_work(c);h=digest(c)
            # Fail after real funding, acceptance and raw transfer but before craft start commits.
            c.execute('begin immediate')
            try:
                with patch.object(s.craft,'process_order',side_effect=RuntimeError('injected native craft failure')):s.step(c,'work:0')
                raise AssertionError('failure not reached')
            except RuntimeError as e:assert str(e)=='injected native craft failure'
            finally:c.rollback()
            check('Failure rolls back funding, acceptance, input, order, action and time together',digest(c)==h)
            c.execute('begin immediate');out=s.step(c,'work:0');trial=gameplay_digest(c);c.rollback()
            check('Start including escrow rollback is exact',digest(c)==h)
            c.execute('begin immediate');out2=s.step(c,'work:0');c.commit()
            check('Start replay produces same receipt and gameplay state',out==out2 and gameplay_digest(c)==trial)
            check('No premature wages or output before native completion',s.accounts(c)[645]['cash']==0 and val(c,'select status from craft_production_orders where id=?',(out['outcome']['order'],))=='in_progress' and s.summary(c)['escrow']==4)
            b=s.board(c);w,m=s.projection(c)
            try:b.fulfil(w,'C-0001','142')
            except ValueError:check('Wrong actor cannot redeem contract',True)
            else:raise AssertionError('wrong actor redeemed')
            try:b.fulfil(w,'C-0001','645')
            except ValueError:check('No early fulfillment without actual output',True)
            else:raise AssertionError('early fulfillment')
            pending=digest(c)
        check('Unfinished order and escrow survive restart',json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',str(db),'verify'],text=True))['digest']==pending)
        with connect(db) as c:
            c.execute('begin immediate');s.step(c,'work:1');c.commit()
            # At day 3 output exists; inject failure after both delivery and wage native changes.
            h=digest(c);orig=s.sync_ledger
            def crash_after(*args,**kw):
                orig(*args,**kw);raise RuntimeError('injected delivery failure')
            c.execute('begin immediate')
            try:
                with patch.object(s,'sync_ledger',side_effect=crash_after):s.step(c,'work:2')
                raise AssertionError('failure not reached')
            except RuntimeError as e:assert str(e)=='injected delivery failure'
            finally:c.rollback()
            check('Output delivery and wage payment roll back together',digest(c)==h)
            c.execute('begin immediate');result=s.step(c,'work:2');trial=gameplay_digest(c);c.rollback()
            c.execute('begin immediate');out=s.step(c,'work:2');c.commit()
            check('Fulfillment deterministic replay across midnight',result==out and trial==gameplay_digest(c))
            check('First delivery agrees with canonical actual action',out==all_results[2])
        # Accepted contract expires while worker is not scheduled: native craft finishes; reward refunds, output reclaimed.
        exp=Path(tmp)/'expire.db';backup(a.base,exp)
        with connect(exp) as c:
            s.install_work(c);c.execute('begin immediate');s.step(c,'expiry-start');c.commit()
            c.execute('begin immediate');s.advance(c,5*48);s.check(c);c.commit()
            check('Accepted expired contract refunds reward and reclaims actual completed goods',s.summary(c)['escrow']==0 and val(c,"select status from work_jobs where contract='C-0001'")=='reclaimed' and s.accounts(c)[645]['cash']==0 and s.board(c).contracts['C-0001'].status==s.Status.EXPIRED)
        unaccepted=Path(tmp)/'open.db';backup(a.base,unaccepted)
        with connect(unaccepted) as c:
            s.install_work(c);c.execute('begin immediate');s.refresh(c);c.commit()
            h=s.raw_available(c);c.execute('begin immediate');s.advance(c,5*48);s.check(c);c.commit()
            check('Untaken expired contract refunds escrow without using inputs',s.summary(c)['escrow']==0 and s.raw_available(c)==h and val(c,'select count(*) from work_jobs')==0 and s.board(c).contracts['C-0001'].status==s.Status.EXPIRED)
        # Abrupt process termination with uncommitted start.
        crash=Path(tmp)/'crash.db';backup(a.base,crash)
        with connect(crash) as c:s.install_work(c);h=digest(c)
        code="import os,sys;from rpg_world.economy import WorkScheduler;from rpg_world.state import connect;s=WorkScheduler(sys.argv[1]);c=connect(sys.argv[2]);c.execute('begin immediate');s.step(c,'crash');os._exit(77)"
        proc=subprocess.run([sys.executable,'-c',code,a.sources,str(crash)])
        with connect(crash) as c:check('Actual interrupted process recovers exact pre-transaction state',proc.returncode==77 and digest(c)==h);s.check(c)
    counts=collections.Counter(r['selected'].split(':')[0] for r in all_results)
    return {'parent_digest':parent,'final_digest':final,'tests':tests,'summary':summary,'counts':counts,'meals':len(meals),'wages':sum(r['outcome']['wages_paid'] for r in deliveries),'purchase_chains':sum(any(z['recipe']=='purchase' for z in m['outcome']['chain']) for m in meals),'seconds':round(time.perf_counter()-start,2),'results':all_results}



def main(argv=None):
    return verify_on_copies(
        argv, __doc__, 'Exact historical scheduler parent',
        'Completed 84-action work checkpoint', run_checks, sort_keys=False,
        success_message=lambda report: f"PASS {len(report['tests'])} checks; final {report['final_digest']}")


if __name__ == '__main__':
    main()
