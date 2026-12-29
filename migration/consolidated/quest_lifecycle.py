"""Historical Questless bridge, lifecycle, competition and reconciliation scenarios."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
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
import sys
from pathlib import Path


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
        cmd=[sys.executable,str(args.worker.resolve()),mode,*values]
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
    from migration.consolidated.verify_recovery import digest
    def vote(ids,votes):
        command=[sys.executable,str(args.worker.resolve()),'vote',*map(str,ids),*votes]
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
    cmd=[sys.executable,__file__,'settlement','--fixtures',str(r),'--questless',str(args.questless.resolve()),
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=['bridge', 'lifecycle', 'compete', 'reconcile', 'council','settlement','need'])
    parser.add_argument('--fixtures', type=Path, required=True, help='Historical prototype fixture root')
    parser.add_argument('--questless', type=Path, required=True)
    parser.add_argument('--caerness', type=Path)
    parser.add_argument('--aevum', type=Path)
    parser.add_argument('--maxim', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--database',type=Path)
    parser.add_argument('--quest-save',type=Path)
    parser.add_argument('--worker',type=Path,default=Path(__file__).with_name('exploration_worker.py'))
    parser.add_argument('--worker-source-root',type=Path,help='Pinned worker sources, required for consolidated worker')
    parser.add_argument('--settlement-child',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--crash',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.flags.optimize:parser.error('Assertions must be enabled')
    if args.profile in ('council','settlement') and args.worker.resolve()==Path(__file__).with_name('exploration_worker.py').resolve() and args.worker_source_root is None:parser.error('--worker-source-root required for consolidated worker')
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


if __name__ == "__main__":
    main()
