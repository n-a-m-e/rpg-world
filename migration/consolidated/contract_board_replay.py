import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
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
 subprocess.run([sys.executable,__file__,'--source-root',str(r),'--output',str(p),'--database',str(f),'--profile','reservation-restore','--restore-only'],check=True)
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
