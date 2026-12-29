"""Procurement verification scenarios."""
import sys
from pathlib import Path

# Permit isolated execution from outside the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.scenarios import dispatch as dispatch_profiles, scenario_command, scenario_path, exploration_command
import sys as _sys
from pathlib import Path as _Path
from rpg_world.characters import procurement_candidates
from rpg_world.economy import (procurement_balances, council_settlement as native_council_settlement,
    post_external_procurement, present_procurement, advance_quest_projection, save_quest_projection,
    advance_procurement_projection, open_procurement_contracts, project_procurement_terminal,
    reconcile_procurement, procurement_shortfall, competitive_procurement)
from types import SimpleNamespace as N
from rpg_world.state import backup, sha, verify_checkpoint, persist_checkpoint_payload, has_integration_receipt, record_integration_receipt
from contextlib import closing
import subprocess
import argparse
import json
import os
import sqlite3
from rpg_world.characters import score_named_actions,supplier_allocation_feedback
from rpg_world.economy import dispatch_trade,buyer_offer_scores,conditional_joint_purchase

# Contract board replay
def contract_board_replay_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.economy import fulfil_historical_procurement, historical_procurement_world, historical_procurement_observation, procurement_balances, settle_native_trade, verify_procurement_ledger, historical_reservation_probe,load_historical_board,persist_historical_board,local_stock_projection,reserve_procurement,reject_reservation_conflicts,native_stock_quantity
    from rpg_world.characters import learn_checkpoint_memory, historical_procurement_scores
    from rpg_world.characters import persist_memory
    from rpg_world.state import advance_native_day, record_integration_receipt, has_integration_receipt, persist_checkpoint_payload, backup, sha, digest,historical_popsim_snapshot,persist_historical_popsim
    import sys,os,sqlite3,json,hashlib
    from pathlib import Path
    from types import SimpleNamespace as N
    from dataclasses import asdict
    import argparse
    parser=argparse.ArgumentParser(description="Historical migration regression candidate; use trusted pinned sources and fixtures")
    parser.add_argument("--source-root",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--fixture",type=Path)
    parser.add_argument("--database",type=Path,required=True)
    parser.add_argument("--profile",choices=["reservation","board","actor","actor-results","reservation-restore"],default="reservation")
    parser.add_argument("--crash",action="store_true")

    parser.add_argument("--restore-only",action="store_true",help=argparse.SUPPRESS)
    a=parser.parse_args()
    if a.profile=="actor-results" and a.crash: parser.error("Historical actor-results has no crash injection")
    if sys.flags.optimize: parser.error("Assertions must be enabled")
    r=a.source_root.resolve(strict=True)
    p=a.output.resolve()
    if not a.restore_only: p.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(r/'replan/popsim-main/src'))
    from popsim.resources import Economy
    from popsim.primitives import operate,DomainConflict,available

    def reservation_restore():
     if a.crash: parser.error('reservation-restore has no crash injection')
     f=p/'world.db'
     backup(a.database, f)
     with sqlite3.connect(f) as c:
      day=c.execute('select day from integration_checkpoint').fetchone()[0]; actor='645'; loc=str(c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]); qty=native_stock_quantity(c,113,2,zero_missing=False); assert qty==12
      e=local_stock_projection(Economy,actor,loc,'food:113',qty)
      e=reserve_procurement(e,operate,actor,'test-next-reservation','food:113',2,day*48,day*48+1)
      c.execute('create table if not exists integration_popsim(day integer primary key,snapshot text,sha256 text)'); persist_historical_popsim(c,day,e,mode='insert'); c.commit(); before=digest(c)
     import subprocess
     subprocess.run([*scenario_command('contract_board_replay'),'--source-root',str(r),'--output',str(p),'--database',str(f),'--profile','reservation-restore','--restore-only'],check=True)
     with sqlite3.connect(f.resolve().as_uri()+'?mode=ro',uri=True) as c:
      assert digest(c)==before; assert c.execute('pragma integrity_check').fetchone()[0]=='ok'; assert not c.execute('pragma foreign_key_check').fetchall()

    def verify_restored_reservation_probe():
     with sqlite3.connect(a.database.resolve(strict=True).as_uri()+'?mode=ro',uri=True) as c:
      day=c.execute('select day from integration_checkpoint').fetchone()[0]; e=historical_popsim_snapshot(c,day,Economy); blob=c.execute('select snapshot from integration_popsim').fetchone()[0]; assert e.holdings['food:113']['quantity']==native_stock_quantity(c,113,2,zero_missing=False); assert available(e,'food:113')==10
      fail=reject_reservation_conflicts(e,operate,DomainConflict,'645','competitor',day*48,day*48+1,
        [('time','645',1),('stock','food:113',11)],snapshot=asdict)
      result={'day':day,'stock':12,'reserved':2,'available':10,'conflicts':fail,'snapshot_bytes':len(blob),'fixture_reservation':True}; print(json.dumps(result)); (p/'results.json').write_text(json.dumps(result,indent=2))

    if a.profile=='reservation-restore':
     if a.restore_only: verify_restored_reservation_probe()
     else: reservation_restore()
     sys.exit(0)
    if a.restore_only: parser.error('--restore-only requires reservation-restore')
    if a.fixture is None: parser.error('--fixture required for contract profiles')
    q=next((r/'quest_bridge/src').iterdir());sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(q/'src')]
    from engine import db,simulation,merchant
    from questless.contracts.needs import NeedTracker
    from questless.contracts.engine import ContractBoard,ContractTickReport
    from questless.contracts.validation import check_board
    from questless.contracts.provenance import verify
    from questless.sim.ledger import Asset,Ledger
    from questless.sim.entities import ESCROW,TOWN,OUTSIDE,Profession
    import tempfile, pickle
    from questless.contracts.model import Status
    sys.path[:0]=[str(r/"retest/src/Aevum-main/src"),str(r/"retest/src/Maxim-main/src")]
    from aevum.character.decision import score_self_directed_action
    from maxim.decisions.nac import NAc,Valence
    out={}
    sys.path.insert(0,str(r/"replan/popsim-main/src"))
    from popsim.planning import BoundedPlanner,PerceivedState
    from popsim.people import new_person,goal
    from engine import health
    from popsim.resources import Economy
    from popsim.primitives import operate,DomainConflict,available

    for blocked in ((False,True) if a.profile=="actor-results" else (True,)):
     f=(p/f"{blocked}.db") if a.profile=="actor-results" else a.database.resolve()
     if not f.exists():
      backup(a.fixture, f)
     os.environ['CAERNESS_DB_PATH']=str(f)
     with db.connect() as c:
      if a.profile!='actor-results': c.execute('begin immediate')
      if a.profile!='actor-results' and has_integration_receipt(c, 'contract-replay:303'):sys.exit(0)
      d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];price=int(c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]);ids=list(map(str,[seller,buyer]))
      def balances():return procurement_balances(c,(seller,buyer),policy="truncate")
      owner=c.execute("select owner_actor_id from civilian_enterprises where id=?",(seller,)).fetchone()[0]; assert owner==645
      before=balances();w,board,tracker,ledger,npc=historical_procurement_world(before,ids,price,d);reports=[]
      # Two synthetic market observations, not actual elapsed campaign days.
      for tick in (d,d+1):
       if tick>d: advance_native_day(simulation,c,tick)
       current=balances()
       reports.append(historical_procurement_observation(w,board,tracker,npc,ids,price,tick,current,blocked))
      result=dict(before=before,reports=reports,contracts=[],day=simulation.current_day(c),before_settlement=balances()); assert balances()==before
      if a.profile=="actor-results": c.commit()
      if blocked:
       assert len(board.contracts)==1;ct=next(iter(board.contracts.values()));assert not verify(w,ct);scores=historical_procurement_scores(score_self_directed_action,w.tick); result["scores"]=scores; result['actor']=owner; assert c.execute('select current_location_id from actors where id=?',(owner,)).fetchone()[0]==c.execute('select location_id from civilian_enterprises where id=?',(seller,)).fetchone()[0];
       if a.profile=="reservation":e,reservation=historical_reservation_probe(c,owner,seller,buyer,ct,w.tick,before);result["popsim"]=reservation
       board.accept(w,ct.id,ids[0]);
       # Trusted local snapshot of native objects; no independent world simulation.
       if a.profile not in ("actor","actor-results"):
        c.execute('create table if not exists integration_questless(day integer primary key, snapshot blob, sha256 text)')
        persist_historical_board(c,w.tick,(board,tracker,ledger,npc,w.stats),mode='insert')
        (board,tracker,ledger,npc,stats),_=load_historical_board(c,w.tick)
        w.ledger=ledger;w.needs=tracker;w.npcs={n.id:n for n in npc};w.stats=stats;ct=board.contracts[ct.id]
        assert ct.status==Status.ACCEPTED;check_board(w,board);assert not verify(w,ct)
        result['accepted_board_restored']=True
        fulfil_historical_procurement(w,board,ct,ids[0],check_board)
        persist_historical_board(c,w.tick,(board,tracker,ledger,npc,w.stats),mode='replace')
        assert ct.reward==ct.qty*price
       else:fulfil_historical_procurement(w,board,ct,ids[0],check_board);assert ct.reward==ct.qty*price
       if a.profile=="actor-results": c.execute("begin immediate")
       cid=settle_native_trade(c,merchant,buyer,offer,ct.qty,{'questless_contract':ct.id});
       if a.crash:os._exit(76)
       if a.profile!="actor-results": c.execute("update enterprise_accounts set created_at=? where source_kind='merchant_contract' and source_id=?",(f'campaign-day-{w.tick}',cid))
       after=balances()
       if a.profile=="reservation":e.holdings[f"food:{seller}"]["quantity"]=after[str(seller)]["food"];e.reservations.clear();result["popsim"]["released"]=True;result["popsim"]["final_stock"]=e.holdings[f"food:{seller}"]["quantity"]
       verify_procurement_ledger(after,ledger,Asset,ids);result.update(contracts=[asdict(ct)],native_contract=cid,after=after,escrow=ledger.balance(ESCROW,Asset.COIN));original=c.execute('select sha256 from integration_checkpoint').fetchone()[0]; existing=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(owner,)).fetchone(); blob=existing[0] if existing else None; assert not existing or sha(blob)==existing[1]
       result['learning'],blob=learn_checkpoint_memory(NAc,blob if blob else None,clock=float(w.tick*86400),
           signature='procurement:C-0001',outcome='fulfilled',valence=Valence.POSITIVE,
           verify_reload=True,stamp_link=a.profile!="actor-results")
       persist_memory(c,owner,blob,historical=True,mode='replace'); assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==original; result['investigator_unchanged']=True; result['memory_owner']=owner;s['contract_fixture_test']=result;s['current_projection']['economic_projection']=after;s['current_projection']['plan_status']='invalidated: inventory changed'
      else:assert not board.contracts;result['after']=balances()
      s['contract_clock_test']=result;s['day']=d+1;s['current_projection']={'day':d+1,'economic_projection':balances(),'plan_status':'invalidated','memory_status':'historical; not advanced','location_status':'requires refresh'};persist_checkpoint_payload(c,s,day=d+1,default=str)
      if a.profile!="actor-results": c.execute('update world_state set updated_at=?',(f'campaign-day-{d+1}',));c.execute('update process_execution_log set created_at=? where day=?',(f'campaign-day-{d+1}',d+1));record_integration_receipt(c,'contract-replay:303',d+1,'contract')
      c.commit();assert simulation.current_day(c)==d+1
      assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();out[str(blocked)]=result
    (p/'results.json').write_text(json.dumps(out,default=str,indent=2));print(json.dumps(out,default=str))

# Contract procurement
def contract_procurement_main():
    import sys as _sys
    from pathlib import Path as _Path
    from rpg_world.economy import fulfil_historical_procurement, historical_procurement_world, historical_procurement_observation, procurement_balances, settle_native_trade, verify_procurement_ledger
    from rpg_world.characters import learn_checkpoint_memory, historical_procurement_scores
    from rpg_world.state import advance_native_day, persist_checkpoint_payload, backup, sha
    import sys,os,sqlite3,json,hashlib
    from pathlib import Path
    from types import SimpleNamespace as N
    from dataclasses import asdict
    import argparse
    parser=argparse.ArgumentParser(description="Historical contract generation, settlement and learning profiles")
    parser.add_argument('--profile', choices=['contract','clock','learning'], default='learning')
    for name in ('caerness','questless','database','output'):
     parser.add_argument('--'+name,type=Path,required=True)
    for name in ('aevum','maxim'):
     parser.add_argument('--'+name,type=Path)
    a=parser.parse_args()
    clock=a.profile!='contract'; learning=a.profile=='learning'
    for path in [a.caerness,a.questless]+([a.aevum,a.maxim] if learning else []):
     if path is None or not path.is_dir(): parser.error('Required upstream source directory missing: '+str(path))
    if not a.database.is_file(): parser.error('Input database missing')
    p=a.output.resolve(); p.mkdir(parents=True,exist_ok=False)
    sys.path[:0]=[str(a.caerness.resolve()),str(a.questless.resolve())]
    from engine import db,simulation,merchant
    from questless.contracts.needs import NeedTracker
    from questless.contracts.engine import ContractBoard,ContractTickReport
    from questless.contracts.validation import check_board
    from questless.contracts.provenance import verify
    from questless.sim.ledger import Asset,Ledger
    from questless.sim.entities import ESCROW,TOWN,OUTSIDE,Profession
    import tempfile
    if learning:
     sys.path[:0]=[str(a.aevum.resolve()),str(a.maxim.resolve())]
     from aevum.character.decision import score_self_directed_action
     from maxim.decisions.nac import NAc,Valence
    out={}
    for blocked in (False,True):
     f=p/f'{blocked}.db'
     backup(a.database, f)
     os.environ['CAERNESS_DB_PATH']=str(f)
     with db.connect() as c:
      d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];price=int(c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]);ids=list(map(str,[seller,buyer]))
      def balances():return procurement_balances(c,(seller,buyer),policy="truncate")
      before=balances();w,board,tracker,ledger,npc=historical_procurement_world(before,ids,price,d);reports=[]
      # Contract profile uses synthetic observations; clock and learning advance Caerness.
      for tick in (d,d+1):
       if clock and tick>d: advance_native_day(simulation,c,tick)
       current=balances() if clock else before
       reports.append(historical_procurement_observation(w,board,tracker,npc,ids,price,tick,current,blocked))
      result=dict(before=before,reports=reports,contracts=[])
      if clock:
       result.update(day=simulation.current_day(c),before_settlement=balances()); assert balances()==before; c.commit()
      if blocked:
       assert len(board.contracts)==1;ct=next(iter(board.contracts.values()));assert not verify(w,ct)
       if learning:
        scores=historical_procurement_scores(score_self_directed_action,w.tick); result["scores"]=scores
       board.accept(w,ct.id,ids[0]);fulfil_historical_procurement(w,board,ct,ids[0],check_board);assert ct.reward==ct.qty*price
       c.execute('begin immediate');cid=settle_native_trade(c,merchant,buyer,offer,ct.qty,{'questless_contract':ct.id});after=balances();verify_procurement_ledger(after,ledger,Asset,ids);result.update(contracts=[asdict(ct)],native_contract=cid,after=after,escrow=ledger.balance(ESCROW,Asset.COIN))
       if learning:
        blob,h=c.execute('select memory,sha256 from integration_checkpoint').fetchone();assert sha(blob)==h
        result['learning'],blob=learn_checkpoint_memory(NAc,blob,
            clock=json.loads(blob)['saved_at']+86400,signature='procurement:C-0001',
            outcome='fulfilled',valence=Valence.POSITIVE,verify_reload=True)
        c.execute('update integration_checkpoint set memory=?,sha256=?',(blob,sha(blob)))
       s['contract_fixture_test']=result;s['current_projection']['economic_projection']=after;s['current_projection']['plan_status']='invalidated: inventory changed'
       if not clock: persist_checkpoint_payload(c,s,default=str)
       c.commit()
      else:assert not board.contracts;result['after']=balances()
      if clock:
       s['contract_clock_test']=result;s['day']=d+1;s['current_projection']={'day':d+1,'economic_projection':balances(),'plan_status':'invalidated','memory_status':'historical; not advanced','location_status':'requires refresh'};persist_checkpoint_payload(c,s,day=d+1,default=str);c.commit();assert simulation.current_day(c)==d+1
      assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();out[str(blocked)]=result
    (p/'results.json').write_text(json.dumps(out,default=str,indent=2));print(json.dumps(out,default=str))

# Quest lifecycle
def copy_db(source, dest):
    backup(source, dest)


def advance(c, s, simulation, cid, ct):
    return advance_procurement_projection(c,s,simulation,cid,ct.qty)


def council_procurement(c,difficulty,simulation,opportunity,Simulation,quest_source,quest_output,worker):
    """Independent specialist proposal scenario; Caerness owns campaign state."""
    day,s,blob=verify_checkpoint(c,simulation.current_day(c))
    seller,buyer,offer=s['trade_fixture']
    stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(seller,)).fetchone()[0]
    mission=worker('spy',str(difficulty))
    success=bool(mission['rewards'].get('intel_gathered'))
    vote=worker('vote','142','645','140','yes' if success else 'no','yes','no')
    qs=Simulation.load(quest_source)
    offset=day-qs.day
    end=advance_quest_projection(c,qs,simulation,7)
    candidates=open_procurement_contracts(qs.contracts())
    posted=[]
    if vote=='adopted':
        for ct in candidates[:1]:
            pid=post_external_procurement(c,opportunity,142,645,ct.id,ct.qty,ct.reward,label='Council procurement')
            posted.append(pid)
    qb=save_quest_projection(qs,Simulation,quest_output)
    result=dict(start=day,end=end,mission=mission,vote=vote,stock_at_start=stock,quest_day=qs.day,
                offset=offset,candidates=len(candidates),posted=posted,quest_hash=sha(qb))
    s.update(politics=result,quest_save_hex=qb.hex(),day=end,
             location=c.execute('select current_location_id from actors where id=142').fetchone()[0])
    simulation.log_event(c,simulation.SimEvent(end,'council_procurement','Council procurement',json.dumps(result),
                                               source_actor_id=142,visibility='private'))
    persist_checkpoint_payload(c,s,day=end,checkpoint_id=1)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def verify_council(c,simulation,result):
    day,s,_=verify_checkpoint(c,simulation.current_day(c))
    assert day==result['end']
    assert sha(bytes.fromhex(s['quest_save_hex']))==result['quest_hash']
    assert s['politics']==result
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()


def run_council(args,p,r):
    from engine import db,simulation,opportunity
    from questless import Simulation
    source=args.database or r/'unified_explore/100.db'
    quest=args.quest_save or r/'quest_bridge/shortfall.quest'
    def worker(mode,*values):
        cmd=exploration_command(args.worker,mode,*values)
        if args.worker_source_root:
            cmd.extend(['--source-root',str(args.worker_source_root.resolve())])
            if mode=='spy':cmd.extend(['--spy-profile','council'])
        return json.loads(subprocess.check_output(cmd))
    out=[]
    previous=os.environ.get('CAERNESS_DB_PATH')
    try:
        for difficulty in (1,5):
            dest=p/f'{difficulty}.db';backup(source,dest)
            os.environ['CAERNESS_DB_PATH']=str(dest)
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                result=council_procurement(c,difficulty,simulation,opportunity,Simulation,quest.resolve(strict=True),p/f'{difficulty}.quest',worker)
            with closing(db.connect()) as c:verify_council(c,simulation,result)
            out.append(result);print(result,flush=True)
    finally:
        if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
        else:os.environ['CAERNESS_DB_PATH']=previous
    (p/'results.json').write_text(json.dumps(out,indent=2))


def council_settlement(c,approved,simulation,merchant,Ledger,Asset,vote_worker,*,crash=False):
    """Historical bounded council trade and reconciliation; caller owns transaction."""
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    s=json.loads(raw);assert d==simulation.current_day(c)
    key='council-settlement:302'
    if has_integration_receipt(c,key):return None
    seller,buyer,offer=s['trade_fixture']
    def after_trade(cid):
        if crash:os._exit(75)
        # Preserve the historical deterministic campaign-day native audit marker.
        c.execute("update enterprise_accounts set created_at=? where source_kind='merchant_contract' and source_id=?",(f'campaign-day-{d}',cid))
    result=native_council_settlement(c,merchant,Ledger,Asset,
        lambda mode,payload:vote_worker(payload['members'],payload['votes']),d,key,seller,buyer,offer,
        [142,645,140],['yes' if approved else 'no','yes','no'],balance_policy='truncate',after_trade=after_trade)
    cid=result['contract'];after=result['after']
    s['settlement']=result
    s['current_projection'].update(plan_status='invalidated: inventory changed' if cid else 'invalidated: council rejected',
                                   economic_projection=after)
    record_integration_receipt(c,key,d,'council_settlement')
    persist_checkpoint_payload(c,s)
    assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
    assert not c.execute('pragma foreign_key_check').fetchall()
    return result


def need_projection(c,NeedTracker,Ledger,Asset,ContractBoard,check_board,ESCROW):
    d,raw=c.execute('select day,payload from integration_checkpoint').fetchone()
    seller,buyer,offer=json.loads(raw)['trade_fixture']
    price=c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]
    assert price>0
    balances=procurement_balances(c,(seller,buyer),policy='truncate')
    ledger=Ledger();ledger.open_account(ESCROW,{})
    for i,b in balances.items():ledger.open_account(i,{Asset(k):v for k,v in b.items()})
    ledger.seal()
    needs=procurement_shortfall(balances,seller,buyer,price,5)
    gap,affordable,unfilled,unaffordable=(needs[k] for k in ('gap','affordable','unfilled','unaffordable'))
    rec=N(unmet={Asset.FOOD:gap},unfilled={Asset.FOOD:unfilled},unaffordable={Asset.FOOD:unaffordable})
    npc=N(id=str(buyer),account=str(buyer),site_account=str(buyer),history=[rec],traits=N(patience=2))
    w=N(tick=d,npcs={npc.id:npc},npcs_in_order=lambda:[npc],stats=[N(market={},produced_by_site={})],
        config=N(contracts=N(transport_backlog_days=2,max_open=10)),ledger=ledger)
    tracker=NeedTracker();tracker.update(w);board=ContractBoard();check_board(w,board)
    assert not tracker.persistent(w)
    return dict(day=d,balances=balances,price=price,target=5,gap=gap,affordable=affordable,unfilled=unfilled,
                poverty_days=dict(tracker.poverty_days),persistent_needs=len(tracker.persistent(w)),board_invariants=True)


def run_need(args,p,r):
    from questless.contracts.needs import NeedTracker
    from questless.contracts.engine import ContractBoard
    from questless.contracts.validation import check_board
    from questless.sim.ledger import Asset,Ledger
    from questless.sim.entities import ESCROW
    source=(args.database or r/'unified_settlement/continuous.db').resolve(strict=True)
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as c:
        result=need_projection(c,NeedTracker,Ledger,Asset,ContractBoard,check_board,ESCROW)
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert not c.execute('pragma foreign_key_check').fetchall()
    (p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


def settlement_driver(args,p,r):
    from engine import db,simulation,merchant
    from questless.sim.ledger import Ledger,Asset
    from tests.scenarios.replay import replay_file_digest as digest
    def vote(ids,votes):
        command=exploration_command(args.worker,'vote',*map(str,ids),*votes)
        if args.worker_source_root:command.extend(['--source-root',str(args.worker_source_root.resolve())])
        return json.loads(subprocess.check_output(command))
    def act(f,approved,crash=False):
        previous=os.environ.get('CAERNESS_DB_PATH');os.environ['CAERNESS_DB_PATH']=str(f)
        try:
            with closing(db.connect()) as c,c:
                c.execute('begin immediate')
                return council_settlement(c,approved,simulation,merchant,Ledger,Asset,vote,crash=crash)
        finally:
            if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
            else:os.environ['CAERNESS_DB_PATH']=previous
    def snap(f):
        with closing(sqlite3.connect(f.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
            assert not c.execute('pragma foreign_key_check').fetchall()
        return digest(f,trailing_newline=True)
    if args.settlement_child:
        act(args.settlement_child.resolve(strict=True),True,args.crash);return
    p.mkdir(parents=True,exist_ok=False)
    source=args.database or r/'unified_exit/continuous.db'
    fs=[p/(x+'.db') for x in ('continuous','recovered','rejected')]
    for f in fs:backup(source,f)
    before=snap(fs[1]);act(fs[0],True)
    cmd=[*scenario_command('quest_lifecycle'),'settlement','--fixtures',str(r),'--questless',str(args.questless.resolve()),
         '--caerness',str(args.caerness.resolve()),'--output',str(p),'--worker',str(args.worker.resolve()),
         '--settlement-child',str(fs[1])]
    if args.worker_source_root:cmd.extend(['--worker-source-root',str(args.worker_source_root.resolve())])
    assert subprocess.run([*cmd,'--crash']).returncode==75
    assert snap(fs[1])==before
    subprocess.run(cmd,check=True);h=snap(fs[0]);assert h==snap(fs[1])
    act(fs[1],True);assert h==snap(fs[1])
    act(fs[2],False)
    out={}
    for f in fs:
        with closing(sqlite3.connect(f.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            out[f.stem]=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['settlement']
    out.update(rollback=True,full_sql_equal=True,duplicate_noop=True,sha256=h)
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))


def quest_lifecycle_main():
    parser = argparse.ArgumentParser(description='Historical Questless bridge, lifecycle, competition and reconciliation scenarios.')
    parser.add_argument('profile', choices=['bridge', 'lifecycle', 'compete', 'reconcile', 'council','settlement','need'])
    parser.add_argument('--fixtures', type=Path, required=True, help='Historical prototype fixture root')
    parser.add_argument('--questless', type=Path, required=True)
    parser.add_argument('--caerness', type=Path)
    parser.add_argument('--aevum', type=Path)
    parser.add_argument('--maxim', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--database',type=Path)
    parser.add_argument('--quest-save',type=Path)
    parser.add_argument('--worker',type=Path,default=scenario_path('exploration_worker'))
    parser.add_argument('--worker-source-root',type=Path,help='Pinned worker sources, required for consolidated worker')
    parser.add_argument('--settlement-child',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--crash',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    if args.profile in ('council','settlement') and args.worker.resolve()==scenario_path('exploration_worker').resolve() and args.worker_source_root is None:parser.error('--worker-source-root required for consolidated worker')
    if args.profile not in ('reconcile','need') and not args.caerness:
        parser.error('--caerness required')
    if args.profile == 'compete' and not (args.aevum and args.maxim):
        parser.error('--aevum and --maxim required')
    sys.path[:0] = [str(x.resolve()) for x in [args.caerness, args.questless / 'src', args.aevum, args.maxim] if x is not None]
    if args.settlement_child and args.profile!='settlement':parser.error('Settlement profile required')
    if args.crash and not args.settlement_child:parser.error('Crash only supported for child')
    if args.profile=='settlement':return settlement_driver(args,args.output.resolve(),args.fixtures.resolve())
    args.output.mkdir(parents=True, exist_ok=False)
    if args.profile=='need':return run_need(args,args.output.resolve(),args.fixtures.resolve())
    if args.profile=='council':return run_council(args,args.output.resolve(),args.fixtures.resolve())
    globals()[args.profile](args.output.resolve(), args.fixtures.resolve(), args.questless.resolve())

def bridge(p, fixtures, q):
    from engine import db,simulation,opportunity
    from questless import Simulation
    out={}
    for branch in ['fulfilled','shortfall']:
     dest=p/(branch+'.db')
     source=fixtures/('buyer_response' if branch=='fulfilled' else 'loyalty')/'loyalty.db'
     copy_db(source, dest)
     os.environ['CAERNESS_DB_PATH']=str(dest)
     with db.connect() as c:
      qty=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=109').fetchone()[0];gap=max(0,5-qty);day=simulation.current_day(c)
      s=Simulation.from_scenario(q/'scenarios/baseline.toml');s.step(14)
      if gap:s.shock('site_output',1-gap/ (5/0.6),25,'external shortage','farms')
      ids=s.step(25);posted=[]
      for cid in ids:
       ct=s.contract(cid)
       if str(ct.good)!='food' or str(ct.status)!='open':continue
       pid=post_external_procurement(c,opportunity,142,99,cid,ct.qty,ct.reward,label='Food procurement');posted.append(dict(id=cid,qty=ct.qty,reward=ct.reward,proposal=pid,status=str(ct.status)))
      save_quest_projection(s,Simulation,p/(branch+'.quest'))
      out[branch]=dict(day=day,qty=qty,gap=gap,contracts=len(ids),food=posted,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
     print(branch,out[branch],flush=True)
    (p/'results.json').write_text(json.dumps(out,indent=2))


def lifecycle(p, fixtures, q):
    b=fixtures/'quest_bridge'
    from engine import db,simulation,opportunity
    from questless import Simulation
    s=Simulation.load(b/'shortfall.quest'); dest=p/'world.db'
    copy_db(b/'shortfall.db', dest)
    os.environ['CAERNESS_DB_PATH']=str(dest)
    rows=json.loads((b/'results.json').read_text())['shortfall']['food']; out={};
    with db.connect() as c:
     day=simulation.current_day(c); print('day',day,'quest',s.day,'player',s.player(),flush=True)
     r=max(rows,key=lambda r:s.quote(r['id']).profit);cid=r['id'];pid=r['proposal'];ct=s.contract(cid)
     iid=present_procurement(c,opportunity,pid,cid,ct.qty,'food');from engine.interactions import apply_player_response; a=apply_player_response(c,iid,99,'accept',day);s.accept(cid)
     try:s.accept(cid);raise AssertionError('duplicate accepted')
     except Exception as e:
      if isinstance(e,AssertionError):raise
      out['duplicate_rejected']=str(e)
     cash=s.player()['coin'];arrival=s.caravan('food',ct.qty);out.update(contract=cid,quantity=ct.qty,reward=ct.reward,cost=cash-s.player()['coin'],arrival=arrival,agreement=str(a))
     timeline=[]
     for i in range(10):
      d=advance(c,s,simulation,cid,ct)
      for r in rows:
       status=str(s.contract(r['id']).status); target={'expired':'expired','fulfilled':'fulfilled'}.get(status)
       if target:project_procurement_terminal(c,r['proposal'],target,d)
      timeline.append({'day':d,'quest_day':s.day,'status':str(s.contract(cid).status),'expired':sum(str(s.contract(r['id']).status)=='expired' for r in rows)})
     out.update(timeline=timeline,cash=s.player()['coin'],statuses=[dict(x) for x in c.execute('select status,count(*) n from opportunity_proposals group by status')],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),interaction_status=c.execute('select status from interactions where id=?',(iid,)).fetchone()[0]);s.save(p/'final.quest');out['reload']=Simulation.load(p/'final.quest').summary()['state_hash']==s.summary()['state_hash']
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out),flush=True)


def compete(p, fixtures, q):
    b=fixtures/'quest_bridge'
    from engine import db,simulation,opportunity
    from engine.interactions import apply_player_response
    from questless import Simulation
    from maxim.decisions.nac import NAc
    from aevum.character.decision import score_self_directed_action
    out={}
    for branch,needs in [('equal',{140:60,645:60}),('urgent',{140:60,645:90})]:
     dest=p/(branch+'.db')
     copy_db(b/'shortfall.db', dest)
     os.environ['CAERNESS_DB_PATH']=str(dest);s=Simulation.load(b/'shortfall.quest');rows=json.loads((b/'results.json').read_text())['shortfall']['food'];row=max([x for x in rows if str(s.contract(x['id']).status)=='open'],key=lambda x:s.quote(x['id']).profit);cid=row['id'];ct=s.contract(cid)
     with db.connect() as c:
      day=simulation.current_day(c);candidates=[]
      for actor in needs:
       n=NAc();path=fixtures/('delayed/delayed-memory.json' if actor==140 else 'buyer_response/loyalty-645.json');n.load(str(path),apply_decay=False);links=n.get_links_for_event('partner:142' if actor==140 else 'supplier:140');v=links[0].predicted_value if links else .5
       char={'needs':{'hunger':needs[actor],'connection':50},'traits':{'rule_obedience':0},'activity_preferences':{'work':100*v,'family_duty':50},'recent_actions':[]};candidates.append((actor,char,v))
      adapter=N(score_action=lambda ch,w,act:score_self_directed_action(ch,w,act)['score'])
      ranked=procurement_candidates(adapter,{'day':day,'hour':10},candidates,historical=True)
      scores=ranked['candidates'];winner=ranked['winner'];assert winner is not None
      if not c.in_transaction:c.execute('begin immediate')
      proposal=competitive_procurement(c,opportunity,142,winner,cid,ct.qty,ct.reward,'food');pid=proposal['proposal'];iid=proposal['interaction'];apply_player_response(c,iid,winner,'accept',day);s.accept(cid)
      cash=s.player()['coin'];s.caravan('food',ct.qty);cost=cash-s.player()['coin'];expired=[]
      for i in range(30):
       d=advance(c,s,simulation,cid,ct)
       for x in rows:
        if str(s.contract(x['id']).status)=='expired' and x['id'] not in expired:
         expired.append(x['id']);project_procurement_terminal(c,x['proposal'],'expired',d,draft_expiry_only=True)
       if str(s.contract(cid).status)=='fulfilled':project_procurement_terminal(c,pid,'fulfilled',d)
      s.save(p/(branch+'.quest'));out[branch]=dict(scores=scores,winner=winner,contract=cid,qty=ct.qty,reward=ct.reward,cost=cost,status=str(s.contract(cid).status),expired=expired,day=d,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()),reload=Simulation.load(p/(branch+'.quest')).summary()['state_hash']==s.summary()['state_hash']);print(out[branch],flush=True)
    (p/'results.json').write_text(json.dumps(out,indent=2))


def reconcile(p, fixtures, q):
    b=fixtures/'quest_compete'
    from questless import Simulation
    out={}
    for branch in ['equal','urgent']:
     dest=p/(branch+'.db')
     copy_db(b/(branch+'.db'), dest)
     s=Simulation.load(b/(branch+'.quest'))
     with sqlite3.connect(dest) as c:
      def inspect():
       return c.execute("select id,status,json_extract(metadata_json,'$.external_contract') from opportunity_proposals where json_extract(metadata_json,'$.external_contract') is not null order by id").fetchall()
      c.execute('begin immediate')
      before=inspect()
      def reconcile():
       return reconcile_procurement(c,lambda cid:str(s.contract(cid).status),retire_nonopen=True)
      changed=reconcile();first=len(changed);second=len(reconcile());after=inspect();assert second==0
      changes=[[r['proposal'],r['contract'],r['status']] for r in changed]
      assert all(str(s.contract(cid).status)=='open' for _,status,cid in after if status=='draft')
      assert [(i,st,k) for i,st,k in before if st=='fulfilled']==[(i,st,k) for i,st,k in after if st=='fulfilled']
      out[branch]=dict(before=before,after=after,changes=changes,first=first,second=second,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
    (p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))

# Trade preferences
def dispatch(merchant,c,buyer,offer,quantity):
 contract=dispatch_trade(c,merchant,buyer,offer,quantity,require_fulfilled=False)
 return c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0]

def finish(c,simulation):
 simulation.advance_connection(c,7)
 return dict(day=simulation.current_day(c),integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))

def joint_procurement(c,branch,prior,simulation,merchant,civilian,agriculture,NAc,score):
 from tests.scenarios.social import social_character,social_tradeoff
 day=simulation.current_day(c)
 loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone()
 supplier=civilian.create_enterprise(c,'Joint test supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99)
 stock=agriculture._stock_upsert(c,supplier,loc,good,10,day)
 offer=merchant.create_trade_offer(c,supplier,stock,10,6)
 ents={a:civilian.create_enterprise(c,'Joint test buyer '+str(a),'merchant_house',location_id=loc,cash=30,owner_actor_id=a) for a in (140,645)}
 choices={};contracts=[]
 for actor,partner in [(140,645),(645,140)]:
  n=NAc();n.load(str(prior/f'{branch}-{actor}.json'),apply_decay=False)
  v=n.get_links_for_event(f'cooperate:{partner}')[0].predicted_value
  sc=social_tradeoff(score,day,social_character(57,50,v),action='cooperate')
  choices[actor]=max(sc,key=sc.get)
 contracts=conditional_joint_purchase(c,merchant,choices,ents,offer,5)
 cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(supplier,*ents.values()))]
 stocks=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (?,?,?) and good_id=? group by enterprise_id',(supplier,*ents.values(),good))]
 end=finish(c,simulation)
 assert end['integrity']=='ok' and not end['fk']
 return dict(choices=choices,contracts=contracts,cash=cash,stocks=stocks,**end)


def run_joint(source,p,memory,db,simulation,merchant,civilian,agriculture,NAc,score):
 out={};previous=os.environ.get('CAERNESS_DB_PATH')
 try:
  for branch in ('full','partial'):
   dest=p/(branch+'.db');backup(source/(branch+'.db'),dest)
   os.environ['CAERNESS_DB_PATH']=str(dest)
   with closing(db.connect()) as c,c:
    c.execute('begin immediate')
    out[branch]=joint_procurement(c,branch,memory or source,simulation,merchant,civilian,agriculture,NAc,score)
 finally:
  if previous is None:os.environ.pop('CAERNESS_DB_PATH',None)
  else:os.environ['CAERNESS_DB_PATH']=previous
 (p/'results.json').write_text(json.dumps(out,indent=2))
 print(json.dumps(out,indent=2))
 return out


def run(profile,source,p,memory,db,simulation,merchant,civilian,agriculture,NAc,Valence,score_self_directed_action):
 out={}
 for branch,need in [('loyalty',0),('financial_pressure',80)]:
  dest=p/(branch+'.db')
  backup(source if profile=='seller' else source/(branch+'.db'),dest)
  os.environ['CAERNESS_DB_PATH']=str(dest)
  with closing(db.connect()) as c, c:
   if profile=='seller':
    n=NAc();n.load(str(memory),apply_decay=False)
    day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock limit 1').fetchone(); seller=civilian.create_enterprise(c,'Test trader','merchant_house',location_id=loc,cash=0,owner_actor_id=140); buyers={t:civilian.create_enterprise(c,'Test buyer '+str(t),'merchant_house',location_id=loc,cash=100,owner_actor_id=t) for t in [645,142]};stock=agriculture._stock_upsert(c,seller,loc,good,5,day)
    char={'needs':{'connection':57,'hunger':need},'traits':{'rule_obedience':0},'activity_preferences':{},'recent_actions':[]}
    scores=buyer_offer_scores(lambda ch,w,act:score_self_directed_action(ch,w,act)['score'],char,{'day':day,'hour':10},n,[(645,4),(142,10)])
    # separate loyalty from financial utility: native score uses price-derived need satisfaction; sweep below
    chosen=max(scores);_,t,price=chosen
    offer=merchant.create_trade_offer(c,seller,stock,5,price,metadata={'experiment':'competing buyers'});status=dispatch(merchant,c,buyers[t],offer,5);end=finish(c,simulation)
    out[branch]=dict(scores=scores,chosen=t,price=price,status=status,cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (?,?,?)',(seller,*buyers.values()))],**end)
   else:
    day=simulation.current_day(c);loc,good=c.execute('select location_id,good_id from commercial_stock where enterprise_id=107').fetchone();alt=civilian.create_enterprise(c,'Alternative supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=99);stock=agriculture._stock_upsert(c,alt,loc,good,10,day);offer=merchant.create_trade_offer(c,alt,stock,10,6);rows=[]
    for actor,ent in [(645,108),(142,109)]:
     qty=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=?',(ent,good)).fetchone()[0];cash=c.execute('select cash from civilian_enterprises where id=?',(ent,)).fetchone()[0];n=NAc();v=supplier_allocation_feedback(n,Valence,140,qty,5)
     # inventory shortfall mapped to need; alternative procurement and waiting are fixture actions
     char={'needs':{'hunger':max(0,5-qty)*16,'connection':40},'traits':{'rule_obedience':0},'activity_preferences':{'socialize':100*v,'work':50},'recent_actions':[]};actions=[{'name':'wait','action_type':'socialize','satisfies':{'connection':40}},{'name':'buy','action_type':'work','satisfies':{'hunger':40}}];scores=score_named_actions(score_self_directed_action,char,lambda:{'day':day,'hour':10},actions);choice=max(scores,key=scores.get);status=None
     if choice=='buy' and cash>=30:
      merchant.observe_trade_offer(c,ent,actor,offer);status=dispatch(merchant,c,ent,offer,5)
     n.save(str(p/f'{branch}-{actor}.json'),overwrite=True);rows.append(dict(actor=actor,initial_qty=qty,initial_cash=cash,expectation=v,scores=scores,choice=choice,status=status))
    end=finish(c,simulation);out[branch]=dict(actors=rows,cash=[list(x) for x in c.execute('select id,cash from civilian_enterprises where id in (107,108,109,?)',(alt,))],stock=[list(x) for x in c.execute('select enterprise_id,sum(quantity) from commercial_stock where enterprise_id in (107,108,109,?) and good_id=? group by enterprise_id',(alt,good))],**end)
  print(branch,out[branch],flush=True)
 (p/'results.json').write_text(json.dumps(out,indent=2))
 return out

def trade_preferences_main():
 parser=argparse.ArgumentParser(description='Historical seller loyalty and buyer response profiles; trusted upstream inputs.')
 parser.add_argument('profile',choices=['seller','buyer','joint'])
 parser.add_argument('--source',type=Path,required=True,help='Seller source DB or buyer directory containing both seller branch DBs')
 parser.add_argument('--memory',type=Path)
 parser.add_argument('--upstream',type=Path,required=True)
 parser.add_argument('--output',type=Path,required=True)
 args=parser.parse_args()
 if sys.flags.optimize:parser.error('Assertions must be enabled')
 if args.profile=='seller' and not args.memory:parser.error('seller requires --memory')
 args.output.mkdir(parents=True,exist_ok=False)
 sys.path[:0]=[str(args.upstream/x) for x in ('Caerness-master','Maxim-main/src','Aevum-main/src')]
 from engine import db,simulation,merchant,civilian,agriculture
 from maxim.decisions.nac import NAc,Valence
 from aevum.character.decision import score_self_directed_action
 if args.profile=='joint':return run_joint(args.source,args.output.resolve(),args.memory,db,simulation,merchant,civilian,agriculture,NAc,score_self_directed_action)
 run(args.profile,args.source,args.output,args.memory,db,simulation,merchant,civilian,agriculture,NAc,Valence,score_self_directed_action)

if __name__ == "__main__":
    dispatch_profiles({
        'contract_board_replay': contract_board_replay_main,
        'contract_procurement': contract_procurement_main,
        'quest_lifecycle': quest_lifecycle_main,
        'trade_preferences': trade_preferences_main,
    })
