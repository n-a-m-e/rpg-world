import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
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
