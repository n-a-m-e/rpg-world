"""Opt-in native verification for each canonical scheduler layer."""
from __future__ import annotations
import argparse
import collections
from contextlib import nullcontext
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from rpg_world.state import backup, connect, data, digest, dump, gameplay_digest, row, sha, val
from rpg_world.economy import WorkScheduler
from rpg_world.supply import SupplyScheduler
from rpg_world.story import StoryScheduler
from rpg_world.information import NewsScheduler

def verify_on_copies(argv, description, base_help, db_help, run_checks, *,
                     sort_keys=True, success_message=None):
    if not __debug__:
        raise RuntimeError("Native regression requires assertions enabled")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--sources', required=True)
    parser.add_argument('--base', required=True, help=base_help)
    parser.add_argument('--db', required=True, help=db_help)
    parser.add_argument('--results', required=True, help='JSON report path')
    args = parser.parse_args(argv)
    base, db, results = (Path(p).resolve() for p in (args.base, args.db, args.results))
    if not base.is_file() or not db.is_file():
        parser.error('Both input checkpoint files must exist')
    if base.samefile(db):
        parser.error('Parent and continuation must be distinct files')
    if results in (base, db) or (results.exists() and
                                  (results.samefile(base) or results.samefile(db))):
        parser.error('Report must not overwrite either input checkpoint')
    # Even the verifier and historical no-op retries use disposable copies.
    # The caller owns the inputs; native test branches must never mutate them.
    with tempfile.TemporaryDirectory(prefix='rpg-native-replay-') as tmp:
        parent = Path(tmp) / 'parent.db'
        continuation = Path(tmp) / 'continuation.db'
        backup(base, parent)
        backup(db, continuation)
        report = run_checks(argparse.Namespace(
            sources=args.sources, base=str(parent), db=str(continuation)))
    results.write_text(json.dumps(report, indent=2, sort_keys=sort_keys))
    message = (success_message(report) if success_message is not None
               else f"ALL {report['passed']} CHECKS PASSED")
    print(message, flush=True)

# Work verification
def check_work(a):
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
            check(ident+' exact no-op retry',s.action_receipt(c,ident)==json.loads(previous) and digest(c)==final)
        c.commit()
        check('Prior continuation has not been overwritten',digest(c)==final)
    fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True))
    check('Fresh process restores exact canonical digest',fresh['digest']==final)
    for name,module in (('scheduler.py','rpg_world.runtime'),('loop.py','rpg_world.environment')):
        cmd=[sys.executable,'-m',module,'--sources',a.sources,'--db',a.db]
        cmd+=['advance','1'] if name=='scheduler.py' else ['run','bypass']
        ret=subprocess.run(cmd,capture_output=True,text=True)
        with connect(a.db) as c:check('Obsolete '+name+' CLI refuses to mutate current campaign',ret.returncode==2 and digest(c)==final)
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'trial.db';backup(a.base,db)
        with connect(db) as c:
            s.install_work(c);h=digest(c)
            # Use the historical input, not the obsolete serial receipt identity.
            start_actor=all_results[0]['actor'];start_choice=all_results[0]['selected']
            assert start_choice=='work:start:C-0001' and start_actor==645
            for phase in ('failure','rollback','commit'):
                c.execute('begin immediate')
                s.instruct(c,'fixture:start',start_actor,start_choice)
                for other, in c.execute('select actor from sched_roster where actor!=? order by actor',(start_actor,)).fetchall():
                    s.instruct(c,f'fixture:wait:{other}',other,'idle',1)
                fault=patch.object(s.craft,'process_order',side_effect=RuntimeError('injected native craft failure')) if phase=='failure' else nullcontext()
                try:
                    with fault:s.simulate_tick(c)
                    assert phase!='failure','failure not reached'
                    receipt=s.action_receipt(c,val(c,"select consumed_action from sched_instructions where id='fixture:start'"))
                    assert receipt and receipt['selected']==start_choice and receipt['outcome']['status']=='in_progress'
                    if phase=='rollback':out=receipt;trial=gameplay_digest(c)
                    else:
                        check('Start replay produces same receipt and gameplay state',receipt==out and gameplay_digest(c)==trial)
                        c.commit()
                except RuntimeError as e:
                    assert phase=='failure' and str(e)=='injected native craft failure'
                finally:
                    if c.in_transaction:c.rollback()
                    if phase!='commit':check('Failure rolls back funding, acceptance, input, order, action and time together' if phase=='failure' else 'Start including escrow rollback is exact',digest(c)==h)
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
            # Reach native craft review through ordinary world ticks, not a serial actor turn.
            order=out['outcome']['order']
            due=val(c,'select next_review_day from craft_production_orders where id=?',(order,))
            c.execute('begin immediate')
            while s.clock(c)<due*48:s.simulate_tick(c)
            assert val(c,'select status from craft_production_orders where id=?',(order,))=='completed'
            c.commit()
            h=digest(c);orig=s.sync_ledger
            def crash_after(*args,**kw):
                orig(*args,**kw)
                if args[3:5]==('C-0001','delivery_and_wage'):raise RuntimeError('injected delivery failure')
            for phase in ('failure','rollback','commit'):
                c.execute('begin immediate')
                s.instruct(c,'fixture:deliver',start_actor,'work:deliver:C-0001',48)
                fault=patch.object(s,'sync_ledger',side_effect=crash_after) if phase=='failure' else nullcontext()
                try:
                    with fault:
                        for _ in range(48):
                            s.simulate_tick(c)
                            action=val(c,"select consumed_action from sched_instructions where id='fixture:deliver'")
                            if action is not None:break
                    assert phase!='failure','failure not reached'
                    receipt=s.action_receipt(c,action)
                    assert receipt and receipt['outcome']['status']=='completed'
                    if phase=='rollback':result=receipt;trial=gameplay_digest(c)
                    else:
                        check('Fulfillment deterministic replay across native review',receipt==result and trial==gameplay_digest(c))
                        c.commit()
                except RuntimeError as e:
                    assert phase=='failure' and str(e)=='injected delivery failure'
                finally:
                    if c.in_transaction:c.rollback()
                    if phase!='commit':check('Output delivery and wage payment roll back together',digest(c)==h)
            historical=all_results[2]
            check('First delivery agrees with canonical actual contract and consequences',
                  receipt['actor']==historical['actor'] and receipt['selected']==historical['selected'] and
                  all(receipt['outcome'][k]==historical['outcome'][k] for k in ('status','contract','wages_paid','delivered')))
        # Accepted contract expires while worker is not scheduled: native craft finishes; reward refunds, output reclaimed.
        exp=Path(tmp)/'expire.db';backup(a.base,exp)
        with connect(exp) as c:
            s.install_work(c);c.execute('begin immediate')
            s.instruct(c,'fixture:start',start_actor,start_choice)
            for other, in c.execute('select actor from sched_roster where actor!=? order by actor',(start_actor,)).fetchall():
                s.instruct(c,f'fixture:wait:{other}',other,'idle',1)
            s.simulate_tick(c);c.commit()
            c.execute('begin immediate');s.instruct(c,'fixture:expiry',start_actor,'work:deliver:C-0001',kind='avoid')
            deadline=s.board(c).contracts['C-0001'].deadline_tick*48
            while s.clock(c)<deadline:s.simulate_tick(c)
            s.check(c);c.commit()
            check('Accepted expired contract refunds reward and reclaims actual completed goods',s.summary(c)['escrow']==0 and val(c,"select status from work_jobs where contract='C-0001'")=='reclaimed' and s.accounts(c)[645]['cash']==0 and s.board(c).contracts['C-0001'].status==s.Status.EXPIRED)
        unaccepted=Path(tmp)/'open.db';backup(a.base,unaccepted)
        with connect(unaccepted) as c:
            s.install_work(c);c.execute('begin immediate');s.refresh(c);c.commit()
            h=s.raw_available(c);c.execute('begin immediate')
            for actor, in c.execute('select actor from sched_roster order by actor').fetchall():
                s.instruct(c,f'fixture:expiry:{actor}',actor,'work:start:C-0001',kind='avoid')
            deadline=s.board(c).contracts['C-0001'].deadline_tick*48
            while s.clock(c)<deadline:s.simulate_tick(c)
            s.check(c);c.commit()
            check('Untaken expired contract refunds escrow without using inputs',s.summary(c)['escrow']==0 and s.raw_available(c)==h and val(c,'select count(*) from work_jobs')==0 and s.board(c).contracts['C-0001'].status==s.Status.EXPIRED)
        # Abrupt process termination with uncommitted start.
        crash=Path(tmp)/'crash.db';backup(a.base,crash)
        with connect(crash) as c:s.install_work(c);h=digest(c)
        code="import os,sys;from rpg_world.economy import WorkScheduler;from rpg_world.state import connect;s=WorkScheduler(sys.argv[1]);c=connect(sys.argv[2]);c.execute('begin immediate');s.instruct(c,'fixture:crash',int(sys.argv[3]),sys.argv[4]);[s.instruct(c,f'fixture:wait:{a}',a,'idle',1) for a, in c.execute('select actor from sched_roster where actor!=? order by actor',(int(sys.argv[3]),)).fetchall()];s.simulate_tick(c);assert c.execute(\"select 1 from work_jobs where status='processing' and actor=?\",(int(sys.argv[3]),)).fetchone();os._exit(77)"
        proc=subprocess.run([sys.executable,'-c',code,a.sources,str(crash),str(start_actor),start_choice])
        with connect(crash) as c:check('Actual interrupted process recovers exact pre-transaction state',proc.returncode==77 and digest(c)==h);s.check(c)
    counts=collections.Counter(r['selected'].split(':')[0] for r in all_results)
    return {'parent_digest':parent,'final_digest':final,'tests':tests,'summary':summary,'counts':counts,'meals':len(meals),'wages':sum(r['outcome']['wages_paid'] for r in deliveries),'purchase_chains':sum(any(z['recipe']=='purchase' for z in m['outcome']['chain']) for m in meals),'seconds':round(time.perf_counter()-start,2),'results':all_results}

# Story verification
def check_story(a):
 s=StoryScheduler(a.sources);tests=[];start=time.perf_counter();cli=[sys.executable,'-m','rpg_world.story']
 def check(name,ok):
  assert ok,name;tests.append(name);print('PASS',name,flush=True)
 with connect(a.base) as c:
  parent=digest(c);old=dict(c.execute('select id,result from sched_actions'));explore=dict(c.execute('select id,result from explore_runs'));initial=s.patterns(c);clock=s.clock(c)
  oldwork={t:[tuple(r) for r in c.execute('select * from '+t)] for t in ('work_contracts','work_jobs','work_events','work_config','work_sites')}
  initial_accounts=s.accounts(c);initial_raw=s.summary(c)['raw_remaining']
  check('Existing asymmetry is native, not seeded','asymmetric_attitudes:142:141' in initial)
 with connect(a.db) as c:
  s.verify_full(c);final=digest(c);summary=s.summary_story(c)
  check('Exact supplied parent checkpoint retained',summary['story_parent']==parent)
  actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'story:%' order by tick_before,id")]
  check('All 126 prior scheduler receipts and exploration receipts unchanged',len(old)==126 and all(val(c,'select result from sched_actions where id=?',(k,))==v for k,v in old.items()) and all(val(c,'select result from explore_runs where id=?',(k,))==v for k,v in explore.items()))
  check('100 sequential committed scheduled actions share native clock',len(actions)==100 and actions[0]['tick_before']==clock and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.clock(c)//48==s.sim.current_day(c))
  check('Prior paid-work ledger is unchanged',all([tuple(r) for r in c.execute('select * from '+t)]==v for t,v in oldwork.items()))
  check('Exhausted raw supply stays exhausted and cash is not minted',s.accounts(c)==initial_accounts and s.summary(c)['raw_remaining']==initial_raw==0)
  firsttick={r[0] for r in c.execute('select id from story_patterns where first_tick=?',(clock,))}
  check('Initial recognized patterns match parent actual native relationship projection',firsttick==set(initial) and len(initial)==155)
  check('Current story index exactly matches native world recomputation',summary['patterns']=={'asymmetric_attitudes':131,'mutual_animosity':24})
  check('Pattern history tracks actual changed relationship without inventing event',summary['pattern_transitions'].get('updated',0)>0 and not any('romance' in r for r in initial))
  contacts=summary['contacts'];closed=[r for r in contacts if r['status'] in ('accepted','rejected')];rejected=next(r for r in closed if r['status']=='rejected')
  check('Real native invitations: four accepted, one rejected, one pending',collections.Counter(r['status'] for r in contacts)=={'accepted':4,'rejected':1,'pending':1} and (rejected['actor'],rejected['target'])==(142,141))
  check('Both scheduled actors autonomously initiated contact',set(r['actor'] for r in contacts)=={142,645})
  check('No fabricated physical meetings, and replies follow native due days',all(not a['outcome']['physical_meeting'] for a in actions if a['outcome']['status']=='invited') and all(r['reply_tick']//48==r['resolved_day'] and r['reply_tick']>r['invitation_tick'] for r in closed))
  for r in closed:
   i,eid,cid=r['interaction'],r['evidence'],r['claim'];expected='accept' if r['status']=='accepted' else 'reject'
   check(f'Contact {i} evidence is the actual recipient action and native directional consequences',val(c,'select source_id from claim_evidence where id=?',(eid,))==val(c,'select id from interaction_actions where interaction_id=? and actor_id=? and action_type=?',(i,r['target'],expected)) and set(tuple(x) for x in c.execute("select source_actor_id,target_actor_id from relationship_history where source_kind='interaction' and source_id=?",(i,)))=={(r['actor'],r['target']),(r['target'],r['actor'])})
   check(f'Contact {i} only participants have evidence and accepted event belief',set(x[0] for x in c.execute('select actor_id from actor_evidence_access where evidence_id=?',(eid,)))=={r['actor'],r['target']} and set(x[0] for x in c.execute("select actor_id from actor_beliefs where claim_id=? and stance='accepts'",(cid,)))=={r['actor'],r['target']})
   m=json.loads(val(c,'select moodlet from story_appraisals where interaction=?',(i,)));learn=json.loads(val(c,'select learning from story_appraisals where interaction=?',(i,)))
   check(f'Contact {i} upstream appraises and learns from actual valence',m['label']==('gratitude' if expected=='accept' else 'resentment') and (m['dp']>0)==(expected=='accept') and (learn['prediction']>.5)==(expected=='accept'))
  check('Aevum later decisions consume same learned memory and mood',any(json.loads(r[0])['social_context']['learned_preference']!=0 and json.loads(r[0])['social_context']['own_pad'][0]<0 for r in c.execute("select decision from sched_actions where id like 'story:%'")))
  check('Maxim memory persisted with validated hash',all(sha(m)==h for m,h in c.execute('select memory,sha256 from explore_memory')) and s.learning_bias(c,142)!=0 and s.learning_bias(c,645)!=0)
  cue=next(x for x in s.visible_cues(c,142) if x['interaction']==rejected['interaction'])
  check('Talktown observed signal is qualified, not private motive',cue['type']=='possible_asymmetric_attitude' and 'does not establish' in cue['text'] and 'declined' in cue['text'])
  check('Uninvolved actor has no access to private reply',not s.visible_cues(c,87) and not any(x['interaction']==rejected['interaction'] for x in s.visible_cues(c,645)))
  check('Recipient sees own actual response, not Aven private feeling',next(x for x in s.visible_cues(c,141) if x['interaction']==rejected['interaction'])['type']=='observed_reply')
  packets=[json.loads(x[0]) for x in c.execute('select packet from story_packets')]
  check('100 native narrative packets, exactly five distinct newly delivered verified cues',len(packets)==100 and sum(len(z['new_cues']) for z in packets)==5==val(c,'select count(*) from story_deliveries') and all(x['text'] in p['narration'] for p in packets for x in p['new_cues']))
  check('Packets do not contain global dramatic index or reverse relationship data',all('story_patterns' not in dump(p) and 'own_trust' not in dump(p) and 'asymmetric_attitudes:' not in dump(p) for p in packets))
  for i in ('story:0','story:1','story:65','story:99','work:0'):
   check(i+' duplicate retry is exact no-op',s.action_receipt(c,i)==json.loads(val(c,'select result from sched_actions where id=?',(i,))) and digest(c)==final)
  s.scene(c,142);s.scene(c,141);check('Read-only scene views preserve exact entire DB',digest(c)==final)
  check('One Sim moodlets decay instead of permanently freezing affect',not s.mood(c,645)['moodlets'] and s.mood(c,142)['pad'][0]>0)
  check('SQLite integrity and reference constraints',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
 fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True))
 check('Fresh process restores exact canonical digest',fresh['digest']==final)
 for name,module,cmd in [('work.py','rpg_world.economy',['advance','1']),('scheduler.py','rpg_world.runtime',['advance','1']),('loop.py','rpg_world.environment',['run','bypass'])]:
  res=subprocess.run([sys.executable,'-m',module,'--sources',a.sources,'--db',a.db,*cmd],capture_output=True,text=True)
  with connect(a.db) as c:check('Obsolete '+name+' cannot mutate canonical campaign',res.returncode==2 and digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_story(c);h=digest(c)
   check('Recognized hidden pattern alone produces no visible cue',not s.visible_cues(c,142))
   actor=actions[0]['actor'];choice=actions[0]['selected'];assert choice.startswith('social:invite:')
   original=s.packet
   def fail_packet(db,action,owner,receipt):
    if owner==actor and receipt['selected']==choice and receipt['outcome']['status']=='invited':
     raise RuntimeError('injected after native invitation')
    return original(db,action,owner,receipt)
   for phase in ('failure','rollback','commit'):
    c.execute('begin immediate');s.instruct(c,'fixture:invite',actor,choice)
    for other, in c.execute('select actor from sched_roster where actor!=? order by actor',(actor,)).fetchall():
     s.instruct(c,f'fixture:wait:{other}',other,'idle',1)
    fault=patch.object(s,'packet',side_effect=fail_packet) if phase=='failure' else nullcontext()
    try:
     with fault:s.simulate_tick(c)
     assert phase!='failure','Did not inject failure'
     receipt=s.action_receipt(c,val(c,"select consumed_action from sched_instructions where id='fixture:invite'"))
     assert receipt and receipt['outcome']['status']=='invited'
     if phase=='rollback':r=receipt;game=gameplay_digest(c)
     else:
      check('Actual invitation replay preserves receipt and gameplay state',r==receipt and gameplay_digest(c)==game)
      c.commit()
    except RuntimeError as e:assert phase=='failure' and str(e)=='injected after native invitation'
    finally:
     if c.in_transaction:c.rollback()
     if phase!='commit':check('Invitation, action, clock and derived index rollback together' if phase=='failure' else 'Explicit rollback of actual invitation is exact',digest(c)==h)
   first=digest(c)
  crashcode='''import os,sys;from rpg_world.state import connect;from rpg_world.story import StoryScheduler;s=StoryScheduler(sys.argv[1]);c=connect(sys.argv[2]);c.execute("begin immediate");s.simulate_tick(c);os._exit(77)'''
  run=subprocess.run([sys.executable,'-c',crashcode,a.sources,str(db)])
  with connect(db) as c:check('Process crash before commit recovers exact pending invitation and time',run.returncode==77 and digest(c)==first)
  # Isolated branch alters native relationship only for testing recognition lifecycle.
  with connect(db) as c:
   before=s.scene(c,142);rid='asymmetric_attitudes:142:141';oldr=row(c,'select * from relationships where actor_a_id=141 and actor_b_id=142');day=s.sim.current_day(c)
   c.execute('begin immediate')
   s.relationships.record_relationship_effect(c,141,142,day,source_kind='test_only',summary='Isolated test fixture',stance_delta=-oldr['stance'],trust_delta=-oldr['trust'],resentment_delta=-oldr['resentment']);change=s.refresh_patterns(c)
   check('Native attitude change resolves recognized pattern',val(c,'select status from story_patterns where id=?',(rid,))=='resolved' and change.get('resolved',0)>0)
   check('Private relationship change alone does not alter observer scene',s.scene(c,142)==before)
   now=row(c,'select * from relationships where actor_a_id=141 and actor_b_id=142')
   s.relationships.record_relationship_effect(c,141,142,day,source_kind='test_only',summary='Isolated restore',stance_delta=oldr['stance']-now['stance'],trust_delta=oldr['trust']-now['trust'],resentment_delta=oldr['resentment']-now['resentment']);change=s.refresh_patterns(c)
   check('Native restored attitude reopens same pattern identity',val(c,'select status from story_patterns where id=?',(rid,))=='active' and change.get('reopened',0)>0);c.rollback()
   check('Recognition lifecycle fixture never alters canonical or pending state',digest(c)==first)
  # Explicit disposable native fixtures exercise three recognizers absent in the live world.
  with connect(db) as c:
   c.execute('begin immediate');day=s.sim.current_day(c)
   x,y=458,193
   for a1,b1 in ((x,y),(y,x)):s.relationships.adjust_relationship(c,a1,b1,day,stance_delta=-200,trust_delta=-200)
   s.refresh_patterns(c)
   check('Sibling animosity predicate uses actual native kinship and directional edges',row(c,"select 1 from story_patterns where id='sibling_animosity:193:458' and status='active'"))
   targets=[r[0] for r in c.execute("select id from actors where actor_type='character' and status='active' and id!=? order by id limit 10",(x,))]
   for target in targets:s.relationships.adjust_relationship(c,x,target,day,stance_delta=-200,trust_delta=-200)
   s.refresh_patterns(c)
   check('Many-adverse-relationships predicate honors Talktown configured threshold',row(c,"select 1 from story_patterns where id='many_adverse_relationships:458' and status='active'"))
   from engine import civilian
   e1=civilian.create_enterprise(c,'Test seller one','shop',owner_actor_id=x,location_id=51)
   e2=civilian.create_enterprise(c,'Test seller two','shop',owner_actor_id=y,location_id=51)
   for e in (e1,e2):c.execute('insert into commercial_stock(enterprise_id,location_id,good_id,quantity,updated_day) values(?,51,2,1,?)',(e,day))
   s.refresh_patterns(c);rid='market_rivalry:193:458'
   check('Market rival recognition requires actual same-location same-good stock and hostile directions',row(c,"select 1 from story_patterns where id=? and status='active'",(rid,)))
   c.execute('update commercial_stock set quantity=0 where enterprise_id=?',(e2,));s.refresh_patterns(c)
   check('Market rivalry resolves when live competition disappears',val(c,'select status from story_patterns where id=?',(rid,))=='resolved')
   c.rollback();check('All test-only family and commercial fixtures roll back exactly',digest(c)==first)
  pending=Path(tmp)/'pending.db';backup(a.db,pending)
  with connect(pending) as c:
   item=row(c,"select x.*,i.response_due_day from story_contacts x join interactions i on i.id=x.interaction where i.status='pending'");assert item
   check('Pending invitation survives checkpoint restore without premature evidence',item['claim'] is None and item['reply_tick'] is None and not row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
   tick=s.clock(c);ticks=max(item['response_due_day'],tick//48+1)*48-tick
  subprocess.run([*cli,'--sources',a.sources,'--db',str(pending),'advance',str(ticks)],check=True,stdout=subprocess.DEVNULL)
  with connect(pending) as c:
   s.verify_full(c)
   check('Pending native invitation resolves normally after fresh process continuation',val(c,'select status from interactions where id=?',(item['interaction'],)) in ('accepted','rejected') and row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
  cancel=Path(tmp)/'cancel.db';backup(a.db,cancel)
  with connect(cancel) as c:
   c.execute('begin immediate');other=val(c,'select id from locations where id!=(select current_location_id from actors where id=?) order by id limit 1',(item['target'],));c.execute('update actors set current_location_id=? where id=?',(other,item['target']));c.commit()
   due=max(item['response_due_day'],s.clock(c)//48+1)*48
   while s.clock(c)<due:
    c.execute('begin immediate');s.simulate_tick(c);c.commit()
    if val(c,'select status from interactions where id=?',(item['interaction'],))!='pending':break
   s.verify_full(c)
   check('Undeliverable local invitation cancels without fake refusal, belief or learning',val(c,'select status from interactions where id=?',(item['interaction'],))=='cancelled' and val(c,'select claim from story_contacts where interaction=?',(item['interaction'],)) is None and not row(c,'select 1 from story_appraisals where interaction=?',(item['interaction'],)))
  priv=Path(tmp)/'privacy.db';backup(a.db,priv)
  with connect(priv) as c:
   before=s.scene(c,142);c.execute('begin immediate');c.execute('delete from actor_evidence_access where actor_id=? and evidence_id=?',(142,rejected['evidence']));check('Even involved actor cue requires available evidence',not any(x['interaction']==rejected['interaction'] for x in s.visible_cues(c,142)));c.rollback()
   check('Evidence isolation test does not modify saved scene',s.scene(c,142)==before)
 with connect(a.db) as c:check('Canonical campaign remains exact after all test branches',digest(c)==final)
 return {'passed':len(tests),'tests':tests,'parent_digest':parent,'canonical_digest':final,'elapsed_seconds':round(time.perf_counter()-start,3),'summary':summary,'actions':actions}

# Supply verification
def check_supply(a):
 s=SupplyScheduler(a.sources);cli=[sys.executable,'-m','rpg_world','--layer','supply'];tests=[];start=time.perf_counter()
 def check(name,ok):
  assert ok,name;tests.append(name);print('PASS',name,flush=True)
 def eq(a,b):return abs(a-b)<1e-7
 def coin(c):return val(c,'select sum(cash) from civilian_enterprises')
 def physical(c):return val(c,'select coalesce(sum(quantity),0) from commercial_stock where good_id in (2,12)')+val(c,"select coalesce(sum(quantity),0) from commercial_shipments where good_id in (2,12) and status in ('in_transit','stalled')")+2*val(c,"select count(*) from work_jobs j join craft_production_orders o on o.id=j.order_id where o.status='in_progress'")
 with connect(a.base) as c:
  original=digest(c);old=dict(c.execute('select id,result from sched_actions'));explore=dict(c.execute('select id,result from explore_runs'));packets=dict(c.execute('select action,packet from story_packets'));fields=[tuple(r) for r in c.execute('select * from agriculture_fields order by id')];harvests=[tuple(r) for r in c.execute('select * from agriculture_harvests order by id')];oldjobs=dict(c.execute('select contract,status from work_jobs'));startcoin=coin(c);startfood=physical(c);tick=s.clock(c)
  beforeqty={i:q for i,q in c.execute('select id,quantity from commercial_stock')};beforecash={i:q for i,q in c.execute('select id,cash from civilian_enterprises')}
 with connect(a.db) as c:
  s.verify_full(c);final=digest(c);summary=s.summary_supply(c);actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'renewal:%' order by tick_before,id")]
  check('Exact supplied story parent checkpoint retained',summary['supply_parent']==original)
  check('All 226 prior scheduler receipts unchanged',len(old)==226 and all(val(c,'select result from sched_actions where id=?',(k,))==v for k,v in old.items()))
  check('Prior exploration receipts and 100 story narration packets unchanged',all(val(c,'select result from explore_runs where id=?',(k,))==v for k,v in explore.items()) and len(packets)==100 and all(val(c,'select packet from story_packets where action=?',(k,))==v for k,v in packets.items()))
  check('Previous work fulfilled records retained',all(val(c,'select status from work_jobs where contract=?',(k,))==v for k,v in oldjobs.items()))
  check('260 additional actions advance same clock without calendar jumps',len(actions)==260 and actions[0]['tick_before']==tick and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.clock(c)//48==s.sim.current_day(c))
  check('No agriculture schedules or harvest history changed',fields==[tuple(r) for r in c.execute('select * from agriculture_fields order by id')] and harvests==[tuple(r) for r in c.execute('select * from agriculture_harvests order by id')])
  orders=summary['supplies'];allocated=[r for r in orders if r['status']=='allocated'];q=sum(r['quantity'] for r in allocated);newjobs=[r for r in summary['jobs'] if r['contract'] not in oldjobs];done=[r for r in newjobs if r['status']=='fulfilled'];aid=summary['aid'];meals=[r for r in actions if r['selected']=='meal' and r['outcome']['status']=='completed'];deliv=[r for r in actions if r['selected']=='market:delivery' and r['outcome']['status']=='completed']
  check('At least two real repeated regional deliveries',len(allocated)>=2 and q>=8)
  participants={87,105,106,107,108,109,summary['receiving']}|{val(c,'select enterprise_id from commercial_shipments where id=?',(r['shipment'],)) for r in orders}
  integrated_before=sum(beforecash.get(k,0) for k in participants);integrated_after=sum(s.cash(c,k) for k in participants)
  check('Integrated employer, workers, reserve, escrow and regional suppliers conserve coin',eq(integrated_before,integrated_after))
  # Native background economy runs simultaneously; unrelated aggregate wagering books gain 4.29.
  background=[(i,q-beforecash.get(i,0)) for i,q in c.execute('select id,cash from civilian_enterprises') if i not in participants and not eq(q,beforecash.get(i,0))]
  check('Unrelated native background income is traceable rather than integration-created coin',eq(coin(c)-startcoin,sum(delta for i,delta in background)) and all(eq(delta,val(c,"select coalesce(sum(amount),0) from enterprise_accounts where enterprise_id=? and day>10 and source_kind='betting_market' and account_kind='revenue'",(i,))) for i,delta in background))
  check('Whole-world grain conservation including in-transit and work-in-process, less actual meals',eq(startfood-len(meals),physical(c)))
  check('Raw budget exactly imported paid quantity plus previous calibrated inputs',eq(summary['raw_budget'],8+q) and eq(summary['raw_remaining']+2*len(summary['jobs']),8+q))
  for r in orders:
   ci,sid,off=r['contract'],r['shipment'],r['offer'];ship=row(c,'select * from commercial_shipments where id=?',(sid,));trade=row(c,'select * from merchant_trade_contracts where id=?',(ci,));listing=row(c,'select * from supply_listings where offer=?',(off,));offer=row(c,'select * from merchant_trade_offers where id=?',(off,));
   check(f'Import {ci} uses pre-existing ordinary listing, received before dispatch, at existing exact quote',json.loads(offer['metadata_json'])['source']=='ordinary_public_market_cycle' and listing['arrival_day']<=r['dispatched_tick']//48 and val(c,'select received_day from merchant_offer_awareness where enterprise_id=? and offer_id=?',(summary['receiving'],off))==listing['arrival_day'] and eq(r['cost'],offer['unit_price']*r['quantity']))
   check(f'Import {ci} physical cargo removed from actual source stock',beforeqty[ship['source_stock_id']]>=r['quantity'] and ship['enterprise_id']==offer['seller_enterprise_id'] and ship['recipient_enterprise_id']==summary['receiving'] and ship['destination_location_id']==51 and ship['origin_location_id']!=51)
   if r['status']=='allocated':
    check(f'Import {ci} native journey takes time and settlement precedes allocation',ship['status']=='delivered' and ship['arrived_day']>ship['started_day'] and r['allocated_tick']//48>=ship['arrived_day'] and trade['status']=='fulfilled' and eq(trade['amount_paid'],r['cost']) and eq(val(c,"select sum(amount) from commercial_cash_transfers where trade_contract_id=? and transfer_kind='trade_settlement'",(ci,)),r['cost']))
   check(f'Import {ci} actual reserve funded in full',eq(val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='supply_reserved' and trade_contract_id is null and to_enterprise_id=?",(summary['receiving'],)),sum(x['cost'] for x in orders)))
  for src in {val(c,'select source_stock_id from commercial_shipments where id=?',(r['shipment'],)) for r in orders}:
   dispatched=val(c,"select sum(quantity) from commercial_shipments where source_stock_id=? and status in ('in_transit','stalled','delivered')",(src,))
   check(f'Native source stock {src} conserved and depleted only by dispatched cargo',eq(val(c,'select quantity from commercial_stock where id=?',(src,)),beforeqty[src]-dispatched))
  check('New real contracts, native craft, actual wage settlement resumed for both actors',len(done)>=2 and set(r['actor'] for r in done)=={142,645} and all(val(c,'select status from craft_production_orders where id=?',(r['order_id'],))=='completed' and eq(val(c,'select sum(quantity_consumed) from craft_input_reservations where order_id=?',(r['order_id'],)),2) and eq(val(c,"select sum(amount) from commercial_cash_transfers where transfer_kind='delivery_and_wage' and json_extract(metadata_json,'$.questless_contract')=?",(r['contract'],)),4) for r in done))
  check('All new jobs follow first actual paid shipment arrival',all(val(c,'select tick_before from sched_actions where id=?',(r['start_action'],))>=min(z['allocated_tick'] for z in allocated) for r in newjobs))
  check('At-floor ration transfers use existing employer stock, never instantaneous nutrient recovery',len(aid)>=2 and all(next(x for x in actions if x['id']==r['action'])['outcome']['meal_eaten'] is False and next(x for x in actions if x['id']==r['action'])['needs']['hunger']==100 and val(c,'select count(*) from sched_economy_journal where action=?',(r['action'],))==1 for r in aid))
  check('Both actors consume actual meals following ration',all(any(m['actor']==r['actor'] and m['tick_before']>=val(c,'select tick_before from sched_actions where id=?',(r['action'],)) and m['outcome']['food_consumed']==1 for m in meals) for r in aid))
  check('At least one full paid work -> actual funded local purchase -> actual meal chain',any(any(m['actor']==d['actor'] and m['tick_before']>=d['tick_after'] for m in meals) and row(c,'select 1 from sched_actions where actor=? and tick_before<? and json_extract(result,\'$.selected\') like \'work:deliver:%\'',(d['actor'],d['tick_before'])) and val(c,'select status from merchant_trade_contracts where id=?',(d['outcome']['native_contract'],))=='fulfilled' for d in deliv))
  check('Paid stationary deliveries do not pretend the food has been eaten',len(deliv)>0 and all(d['outcome']['meal_eaten'] is False and d['outcome']['before']['cash']-d['outcome']['after']['cash']==4 and d['outcome']['after']['food']-d['outcome']['before']['food']==2 for d in deliv))
  check('Questless daily classification distinguishes observed poverty from unaffordable non-scarcity',len(summary['need_days'])>0 and sum(r['poverty'] for r in summary['need_days'])>0 and all(r['scarcity']==0 for r in summary['need_days']) and all(json.loads(r['records'])['persistent']==[] for r in summary['need_days']))
  check('New story packets remain observation-specific and preserve prior knowledge',val(c,'select count(*) from story_packets')==360 and val(c,'select count(*) from story_appraisals')>=6)
  check('Read-only view and exact no-op retries',all(s.action_receipt(c,i)==json.loads(val(c,'select result from sched_actions where id=?',(i,))) and digest(c)==final for i in ['renewal:0','renewal:97','story:65','work:0']) and s.scene(c,142)['actor']==142 and digest(c)==final)
  check('SQLite integrity and foreign keys',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
 fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True,stderr=subprocess.DEVNULL));check('Fresh process restores exact native and adapter state',fresh['digest']==final)
 for name,module,cmd in [('story.py','rpg_world.story',['advance','1']),('work.py','rpg_world.economy',['advance','1']),('scheduler.py','rpg_world.runtime',['advance','1']),('loop.py','rpg_world.environment',['run','old'])]:
  ret=subprocess.run([sys.executable,'-m',module,'--sources',a.sources,'--db',a.db,*cmd],capture_output=True,text=True)
  with connect(a.db) as c:check('Obsolete '+name+' cannot advance canonical state',ret.returncode==2 and digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_supply(c);c.execute('begin immediate');s.simulate_tick(c);c.commit()
   check('New listing subscriptions have actual native future awareness and no premature cargo',val(c,'select count(*) from supply_listings')>=2 and not row(c,'select 1 from supply_orders') and all(r[0]>s.sim.current_day(c) for r in c.execute('select arrival_day from supply_listings')))
   while s.clock(c)<12*48:
    c.execute('begin immediate');s.simulate_tick(c);c.commit()
   check('No order dispatched until awareness is received',s.sim.current_day(c)==12 and not row(c,'select 1 from supply_orders'))
   before=digest(c);stock=physical(c);cash=coin(c);c.execute('begin immediate');dispatch=s.merchant.dispatch_trade_contract
   def fail(*args,**kw):dispatch(*args,**kw);raise RuntimeError('injected after native dispatch')
   try:
    with patch.object(s.merchant,'dispatch_trade_contract',fail):s.simulate_tick(c)
    raise AssertionError('fault did not run')
   except RuntimeError as e:assert str(e)=='injected after native dispatch'
   finally:c.rollback()
   check('Failed dispatch rolls back reserve, native order, source inventory, shipment and clock exactly',digest(c)==before)
   tick=s.clock(c)
   c.execute('begin immediate');s.simulate_tick(c)
   r=[v for v, in c.execute('select result from sched_actions where tick_before=? order by id',(tick,))]
   semantic=gameplay_digest(c);c.rollback();check('Explicit rollback restores exact pre-dispatch state',digest(c)==before)
   c.execute('begin immediate');s.simulate_tick(c)
   r2=[v for v, in c.execute('select result from sched_actions where tick_before=? order by id',(tick,))]
   c.commit();check('Dispatch replay restores same gameplay state and receipts',r==r2 and gameplay_digest(c)==semantic)
   order=row(c,'select * from supply_orders');sh=row(c,'select * from commercial_shipments where id=?',(order['shipment'],));pending=digest(c)
   check('Actual source removed, cargo in transit, reserve intact and no usable new raw grain',eq(physical(c),stock) and eq(coin(c),cash) and s.raw_available(c)==0 and sh['status']=='in_transit' and eq(s.cash(c,s.supply_cfg(c)['receiving']),order['cost']))
  # Restore the actual dispatched cargo in a new process. Native calendar, not a direct delivery call.
  resume=Path(tmp)/'resume.db';backup(db,resume)
  with connect(resume) as c:
   tick=s.clock(c);due=val(c,'select due_day from merchant_trade_contracts where id=?',(order['contract'],))
   ticks=max(due,tick//48+1)*48-tick
  subprocess.run([*cli,'--sources',a.sources,'--db',str(resume),'advance',str(ticks)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  with connect(resume) as c:check('Cargo resumes in fresh process and becomes raw only after native paid arrival',val(c,'select status from supply_orders where contract=?',(order['contract'],))=='allocated' and val(c,'select amount_paid from merchant_trade_contracts where id=?',(order['contract'],))==order['cost'])
  with connect(db) as c:
   c.execute('begin immediate');s.logistics.cancel_shipment(c,order['shipment'],return_to_source=True);s.collect_supply(c);s.verify_full(c)
   check('Native cancellation at origin returns cargo and reserved cash, not new input',val(c,'select status from supply_orders where contract=?',(order['contract'],))=='cancelled' and val(c,'select status from merchant_trade_contracts where id=?',(order['contract'],))=='cancelled' and eq(val(c,'select quantity from commercial_stock where id=?',(sh['source_stock_id'],)),order['initial_stock']) and s.cash(c,s.supply_cfg(c)['receiving'])==0 and s.raw_available(c)==0 and eq(coin(c),cash));c.rollback()
   check('Cancellation test rolled back exactly',digest(c)==pending)
  # Isolated alternate-route case from same parent, no canonical changes.
  reroute=Path(tmp)/'reroute.db';backup(a.base,reroute)
  with connect(reroute) as c:
   s.install_supply(c);c.execute('begin immediate');s.ecology.add_route_condition(c,12,'closure','Isolated test closure',10,end_day=20,accessibility=0);s.subscribe(c);c.commit()
   check('Public information route changes with real native route closure',not row(c,'select 1 from supply_listings where offer=5') or all(x['route']!=12 for x in json.loads(val(c,'select path from supply_listings where offer=5'))['legs']))
  with connect(a.db) as c:check('Canonical continuation unaffected by all failure branches',digest(c)==final)
 return {'passed':len(tests),'tests':tests,'parent_digest':original,'canonical_digest':final,'elapsed_seconds':round(time.perf_counter()-start,3),'summary':summary,'actions':actions,'meals':len(meals),'paid_local_deliveries':len(deliv),'completed_new_jobs':len(done),'grain_before':startfood,'grain_after':physical(connect(a.db)),'integrated_coin_before':integrated_before,'integrated_coin_after':integrated_after,'background_cash_changes':background,'world_coin_before':startcoin}

# News verification
def check_news(a):
 s=NewsScheduler(a.sources);tests=[];start=time.monotonic();cli=[sys.executable,'-m','rpg_world','--layer','news']
 def check(name,x):
  assert x,name
  tests.append(name);print('PASS',name,flush=True)
 with connect(a.base) as b,connect(a.db) as c:
  parent=digest(b);final=digest(c);summary=s.summary_news(c);s.verify_full(c)
  check('Exact preceding checkpoint retained',parent==summary['news_parent'])
  for tab in ['sched_actions','story_packets','explore_runs','explore_stages','explore_visits','explore_maps','explore_reports','explore_checks','explore_learning','supply_orders','supply_aid','sched_economy_journal']:
   # Some previously pending supply orders can complete; this parent has only allocated ones.
   rows=b.execute('select * from '+tab).fetchall()
   columns=[q[1] for q in b.execute('pragma table_info('+tab+')')];pk=[q[1] for q in b.execute('pragma table_info('+tab+')') if q[5]]
   check('All prior '+tab+' rows preserved',all(tuple(row(c,'select * from '+tab+' where '+' and '.join(k+' is ?' for k in pk),tuple(r[k] for k in pk)) or ())==tuple(r) for r in rows))
  actions=[json.loads(r[0]) for r in c.execute("select result from sched_actions where id like 'diffusion:%' order by tick_before")]
  check('140 subsequent scheduler actions, contiguous shared clock',len(actions)==140 and actions[0]['tick_before']==s.clock(b) and all(x['tick_after']==y['tick_before'] for x,y in zip(actions,actions[1:])) and actions[-1]['tick_after']==s.clock(c) and s.sim.current_day(c)==s.clock(c)//48)
  check('Exactly one persisted native story packet per new action',val(c,'select count(*) from story_packets')-val(b,'select count(*) from story_packets')==len(actions))
  origins=c.execute('select * from news_origins order by origin_tick').fetchall()
  check('Historical facts anchored in actual fulfilled native production and wage transfer',len(origins)>=9 and all(val(c,'select status from craft_production_orders where id=(select order_id from work_jobs where contract=?)',(o['contract'],))=='completed' and val(c,'select transfer_kind from commercial_cash_transfers where id=?',(o['transfer'],))=='delivery_and_wage' and val(c,'select actor from sched_actions where id=?',(o['action'],))==o['actor'] and val(c,'select source_id from claim_evidence where id=?',(o['evidence'],))==o['transfer'] for o in origins))
  check('Earlier work knowledge was acquired at installation, not backdated',all(val(c,'select received_day from actor_evidence_access where actor_id=? and evidence_id=?',(o['actor'],o['evidence']))>=s.clock(b)//48 for o in origins))
  relays=c.execute('select n.*,e.reliability,e.metadata_json,b.confidence,b.stance from news_access n join claim_evidence e on e.id=n.evidence join actor_beliefs b on b.actor_id=n.holder and b.claim_id=n.claim where n.hop>0 order by n.tick,n.claim').fetchall()
  check('Native accepted conversation required for every testimony',len(relays)>=3 and all(row(c,"select 1 from news_contacts n join interactions i on i.id=n.interaction join interaction_actions p on p.id=n.proof where n.interaction=? and i.status='accepted' and p.action_type='accept' and p.actor_id=n.target and p.interaction_id=i.id",(r['interaction'],)) for r in relays))
  check('Same identity and actual intermediate source retained, not synthetic independent origins',any(r['hop']>=2 for r in relays) and all(json.loads(r['metadata_json'])['information_id']=='work_info:'+val(c,'select contract from news_origins where claim=?',(r['claim'],)) and val(c,'select holder from news_access where evidence=?',(r['parent_evidence'],))==r['source'] for r in relays))
  check('Original Playing God attenuation applied exactly with recipient-to-sender trust',all(abs(r['reliability']-s.info._testimony_reliability(json.loads(r['metadata_json'])['source_confidence'],val(c,'select reliability from claim_evidence where id=?',(r['parent_evidence'],)),json.loads(r['metadata_json'])['relationship']))<1e-8 and r['reliability']<val(c,'select reliability from claim_evidence where id=?',(r['parent_evidence'],)) for r in relays))
  check('No duplicate grant or confidence laundering through cycles',not c.execute('select n.claim,n.holder,count(*) from news_access n group by n.claim,n.holder having count(*)>1').fetchall() and not c.execute('select n.claim,n.holder from news_access n join actor_evidence_access x on x.actor_id=n.holder join claim_evidence e on e.id=x.evidence_id and e.claim_id=n.claim group by n.claim,n.holder having count(*)!=1').fetchall())
  check('Native evidence access and individual beliefs are the only current belief store',all(row(c,'select 1 from actor_evidence_access where actor_id=? and evidence_id=?',(r['holder'],r['evidence'])) and r['stance'] in ['accepts','uncertain','rejects'] for r in relays) and not c.execute('select 1 from actor_evidence_access a join claim_evidence e on e.id=a.evidence_id join news_origins o on o.claim=e.claim_id left join news_access n on n.evidence=a.evidence_id and n.holder=a.actor_id where n.claim is null').fetchall())
  check('Diffusion snapshot is the upstream read-only projection, with shared origin and actual two-hop reach',any(x['max_hops_from_origin']>=2 and x['reached_agent_count']>=3 for x in summary['diffusion']) and digest(c)==final)
  check('Receipt age measured from original event, not recollection or repeat',all(0<=r['tick']//48-val(c,'select origin_tick from news_origins where claim=?',(r['claim'],))//48<=s.info.MAX_TESTIMONY_AGE_DAYS for r in relays))
  check('At least one received report flowed into native story narration',val(c,'select count(*) from news_deliveries')>=1 and all(any(v['claim']==r['claim'] and 'not a guarantee' in v['text'] for v in data(c,'select packet from story_packets where action=?',(r['action'],))['news_cues']) for r in c.execute('select * from news_deliveries')))
  check('Non-participants cannot see globally known reports',all(not s.scene(c,a)['visible_work_reports'] for a in [141,646] if row(c,'select 1 from actors where id=?',(a,)) and not row(c,'select 1 from news_access where holder=?',(a,))))
  check('Maxim learns from resolved accepted conversation, not unsupported testimony',val(c,"select count(*) from sched_learning where signature='news:exchange'")>=3 and all(row(c,'select 1 from sched_learning where action=? and actor=? and signature=?',(q['action'],q['actor'],'news:exchange')) for q in c.execute("select n.* from news_contacts n join interactions i on i.id=n.interaction where i.status='accepted'")))
  decisions=[json.loads(r[0]) for r in c.execute("select decision from sched_actions where id like 'diffusion:%'")]
  check('Learned social preference is actually applied to later candidate scores',any(d['news_context']['learned_exchange_bias']>0 and d['news_context']['candidates'] for d in decisions))
  work=[d for d in decisions if d['news_context']['work_bonus']>0]
  check('Historical report actually influences an eligible funded work decision',len(work)>0 and any(d['selected'].startswith('work:start:') for d in work))
  check('Work advice never invents eligibility or cash',all(d['news_context']['work_reports'] and any(k.startswith('work:start:') for k in d['scores']) and d.get('work') for d in work))
  counts=collections.Counter(x['selected'].split(':')[0] for x in actions)
  meals=[x for x in actions if x['selected']=='meal' and x['outcome']['status']=='completed'];paid=[x for x in actions if x['selected'].startswith('work:deliver:') and x['outcome']['status']=='completed']
  check('Existing paid work, physical production, hunger and meals continue',bool(meals and paid) and all(o['origin_tick']>=s.clock(b) for o in origins if o['action'].startswith('diffusion:')))
  check('Read-only view, current diffusion and old/new idempotent retries',s.action_receipt(c,actions[0]['id'])==actions[0] and s.action_receipt(c,actions[-1]['id'])==actions[-1] and digest(c)==final)
  check('SQLite integrity and foreign keys',val(c,'pragma integrity_check')=='ok' and not c.execute('pragma foreign_key_check').fetchall())
  # Duplicate and access revocation tests run transactionally and never modify the delivered state.
  r=next(x for x in relays if x['hop']>=2);q=row(c,'select * from news_contacts where interaction=?',(r['interaction'],))
  c.execute('begin immediate')
  assert s.transmit(c,r['source'],r['holder'],r,r['interaction'],q['proof']) is None
  check('Attempted repeat of same information does not add evidence or change confidence',digest(c)==final)
  c.execute('delete from actor_evidence_access where actor_id=? and evidence_id=?',(r['holder'],r['evidence']))
  s.api.belief.recompute_actor_belief(c,r['holder'],r['claim'],day=s.clock(c)//48)
  check('Revoked native access removes report from current narration and ability to relay',not any(v['claim']==r['claim'] for v in s.known(c,r['holder'])) and not any(v['claim']==r['claim'] for v in s.scene(c,r['holder'])['visible_work_reports']))
  c.rollback();check('Revocation branch leaves canonical database byte-equivalent logically',digest(c)==final)
 with tempfile.TemporaryDirectory() as tmp:
  db=Path(tmp)/'branch.db';backup(a.base,db)
  with connect(db) as c:
   s.install_news(c);h=digest(c)
   check('Install grants only origin actor access, no historical omniscience',val(c,'select count(*) from news_origins')==8 and val(c,'select count(*) from news_access')==8 and not row(c,'select 1 from news_access where holder!=source or hop>0'))
   original=s.interactions.create_interaction
   actor=actions[0]['actor'];choice=actions[0]['selected'];assert choice.startswith('news:exchange:')
   def fail(*args,**kw):
    result=original(*args,**kw)
    if args[1]==actor and kw.get('terms',{}).get('news_exchange'):raise RuntimeError('injected after native contact')
    return result
   for phase in ('failure','commit'):
    c.execute('begin immediate');s.instruct(c,'fixture:news',actor,choice)
    for other, in c.execute('select actor from sched_roster where actor!=? order by actor',(actor,)).fetchall():
     s.instruct(c,f'fixture:wait:{other}',other,'idle',1)
    fault=patch.object(s.interactions,'create_interaction',fail) if phase=='failure' else nullcontext()
    try:
     with fault:s.simulate_tick(c)
     assert phase!='failure','injection did not run'
     r=s.action_receipt(c,val(c,"select consumed_action from sched_instructions where id='fixture:news'"))
     assert r
     c.commit()
    except RuntimeError as exc:assert phase=='failure' and str(exc)=='injected after native contact'
    finally:
     if c.in_transaction:c.rollback()
     if phase=='failure':check('Native contact creation failure rolls back receipt, interaction, belief and shared clock',digest(c)==h)
   check('Successful retry creates exactly one pending actual interaction',r['selected'].startswith('news:exchange:') and val(c,'select count(*) from news_contacts')==1 and val(c,'select count(*) from news_access where hop>0')==0)
   before=digest(c);q=row(c,'select * from news_contacts')
  # Restore while pending in fresh process and resolve normally.
  resumed=Path(tmp)/'resume.db';backup(db,resumed)
  with connect(resumed) as c:
   tick=s.clock(c);due=val(c,'select response_due_day from interactions where id=?',(q['interaction'],))
   ticks=max(due,tick//48+1)*48-tick
  subprocess.run([*cli,'--sources',a.sources,'--db',str(resumed),'advance',str(ticks)],check=True,stdout=subprocess.DEVNULL)
  with connect(resumed) as c:
   check('Fresh process resumes pending conversation and native testimony',row(c,'select 1 from news_contacts where interaction=? and reply_tick is not null',(q['interaction'],)) and row(c,'select 1 from news_access where interaction=?',(q['interaction'],)))
  with connect(db) as c:
   # Isolated counterfactual: recipient is in a different actual native settlement at delivery.
   # Use a temporary native actor position, restore before checking branch; no canonical edits.
   c.execute('begin immediate')
   loc=val(c,'select current_location_id from actors where id=?',(q['target'],));other=val(c,'select min(id) from locations where id!=?',(loc,))
   c.execute('update actors set current_location_id=? where id=?',(other,q['target']))
   due=max(val(c,'select response_due_day from interactions where id=?',(q['interaction'],)),s.clock(c)//48+1)*48
   while s.clock(c)<due:s.simulate_tick(c)
   check('Undeliverable contact cancels without native testimony or learning',val(c,'select status from interactions where id=?',(q['interaction'],))=='cancelled' and not row(c,'select 1 from news_access where interaction=?',(q['interaction'],)) and val(c,'select learning from news_contacts where interaction=?',(q['interaction'],)) is None)
   c.rollback();check('Cancellation counterfactual rolls back all changes',digest(c)==before)
 fresh=json.loads(subprocess.check_output([*cli,'--sources',a.sources,'--db',a.db,'verify'],text=True))
 check('Fresh verifier restores identical entire campaign',fresh['digest']==final)
 with connect(a.db) as c:check('All tests and counterfactuals leave canonical checkpoint untouched',digest(c)==final)
 return {'passed':len(tests),'tests':tests,'parent_digest':parent,'canonical_digest':final,'elapsed_seconds':round(time.monotonic()-start,3),'actions':actions,'summary':summary,'meals':len(meals),'new_paid_jobs':len(paid),'action_counts':dict(counts),'work_decisions_using_reports':len(work)}

def main(profile, argv=None):
    """Verify one layer using disposable parent and continuation copies."""
    checks = {
        'work': (check_work, 'Scheduler parent', 'Completed 84-action work checkpoint'),
        'story': (check_story, 'Work parent', 'Completed 100-action story checkpoint'),
        'supply': (check_supply, 'Story parent', 'Completed 260-action supply checkpoint'),
        'news': (check_news, 'Regional supply parent', 'Completed 140-action news checkpoint'),
    }
    check, base_help, db_help = checks[profile]
    options = {}
    if profile == 'work':
        options = dict(sort_keys=False,
            success_message=lambda report: f"PASS {len(report['tests'])} checks; final {report['final_digest']}")
    return verify_on_copies(argv, f'Native {profile} verification', base_help, db_help, check, **options)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=('work', 'story', 'supply', 'news'))
    if len(sys.argv) > 1 and sys.argv[1] in ('work', 'story', 'supply', 'news'):
        main(sys.argv[1], sys.argv[2:])
    else:
        parser.parse_args()
