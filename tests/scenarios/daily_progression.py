import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.economy import procurement_balances,load_historical_board,expire_reservations,persist_historical_board
from rpg_world.supply import historical_daily_need_projection
from rpg_world.upstream import historical_aeon_worker
from rpg_world.characters import restore_memory,apply_daily_need_cycle
from rpg_world.state import advance_native_day, persist_checkpoint_payload, backup, sha, verify_projection_registry,historical_popsim_snapshot,historical_aevum_snapshot,historical_aeon_snapshot,persist_historical_aeon,persist_historical_popsim,persist_historical_aevum
import sys,sqlite3,json,pickle,hashlib
from pathlib import Path
from types import SimpleNamespace as N
from dataclasses import asdict
import argparse
parser=argparse.ArgumentParser(description="Advance a trusted historical checkpoint by one day")
parser.add_argument('--profile', choices=['continue','nextday','cross-day','mission-progress','308','scheduler'], default='scheduler')
parser.add_argument('--source', type=Path, action='append', required=True, help='Pinned upstream import directory; repeat in historical import order')
parser.add_argument('--database', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True, help='New output directory')
parser.add_argument('--aeon-worker', type=Path)
a=parser.parse_args()
if not a.database.is_file(): parser.error('database must exist')
if not all(x.is_dir() for x in a.source): parser.error('source directories must exist')
if a.profile in ('scheduler','308') and (not a.aeon_worker or not a.aeon_worker.is_file()): parser.error('scheduler and 308 require an Aeon worker')
sys.path[:0]=[str(x.resolve()) for x in a.source]
p=a.output
scheduled=a.profile=='scheduler'
clocked=a.profile in ('mission-progress','308','scheduler')
aeon=a.profile in ('308','scheduler')
early=a.profile in ('continue','nextday')

from engine import simulation
from questless.sim.ledger import Asset
from questless.contracts.engine import ContractTickReport
from questless.contracts.validation import check_board
from questless.sim.entities import Profession
from popsim.resources import Economy
from popsim.primitives import available
from aevum.axiom.resolution import apply_awake_need_drift,apply_sleep_need_recovery
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc
import tempfile,subprocess
p.mkdir(parents=True, exist_ok=False)
f=p/'world.db'
backup(a.database, f)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row
 c.execute('begin immediate');day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert (day>=308 if scheduled else day=={'continue':303,'nextday':304,'cross-day':305,'mission-progress':306,'308':307}[a.profile])
 (board,tracker,ledger,npcs,stats),_=load_historical_board(c,day)
 e=historical_popsim_snapshot(c,day,Economy)
 actor,_,t,ch,h=historical_aevum_snapshot(c,day)
 def balances():return procurement_balances(c,(113,114),policy="raw")
 before=balances();advance_native_day(simulation,c,day+1);day+=1;assert balances()==before
 tick=t+48 if scheduled else day*48+{'mission-progress':2,'308':3}.get(a.profile,0)
 if clocked:c.execute("update integration_clock set day=?,tick=?",(day,tick))
 report=historical_daily_need_projection(board,tracker,ledger,npcs,stats,before,day,Asset,Profession,ContractTickReport,check_board)
 assert board.next_id==2 and not board.live()
 persist_historical_board(c,day,(board,tracker,ledger,npcs,stats),mode='replace')
 expired=expire_reservations(e,day*48,preserve_order=True);assert len(expired)==(2 if a.profile=='continue' else 0)
 assert available(e,'food:113')==(before['113']['food'] if scheduled else {'continue':12,'nextday':11,'cross-day':9,'mission-progress':8,'308':7}[a.profile])
 persist_historical_popsim(c,day,e,mode='replace')
 if aeon:
  _,snap,rng=historical_aeon_snapshot(c)
  x=historical_aeon_worker(a.aeon_worker,snap,rng,tick)
  if scheduled:print('mission results',x['results'])
  else:assert not x['results']
  persist_historical_aeon(c,tick,x)
 initial=dict(ch['needs']);apply_daily_need_cycle(ch,apply_awake_need_drift,apply_sleep_need_recovery,awake_hours=16,sleep_hours=8);persist_historical_aevum(c,tick,ch,day=day)
 with tempfile.TemporaryDirectory() as tmp:
  blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();mf=Path(tmp)/'m.json';n=restore_memory(NAc,(blob,h),mf);learning=n.get_links_for_event('procurement:C-0001')[0].predicted_value
 result=dict(day=day,balances=before,contracts=len(board.contracts),next_id=board.next_id,live=len(board.live()),expired_reservations=expired,available=available(e,'food:113'),initial_needs=initial,final_needs=ch['needs'],memory=learning,report=asdict(report))
 s=json.loads(raw);s['day']=day
 if clocked:s[f'day{day-1}_projection']=s['current_projection']
 elif a.profile=='cross-day':s['previous_projection']=s['current_projection']
 s['current_projection']={'day':day,'economic_projection':before,'plan_status':'invalidated','memory_status':'historical; decay disabled','location_status':'requires refresh'}
 if not early:s['current_projection']['actors']={str(i):c.execute('select current_location_id from actors where id=?',(i,)).fetchone()[0] for i in (142,645,106,209)}
 s['continuation_test' if early else f'continuation_day{day}']=result
 persist_checkpoint_payload(c,s,day=day,default=str)
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
 assert not c.execute('pragma foreign_key_check').fetchall()
 if clocked:verify_projection_registry(c,s)
 c.commit()
 print(json.dumps(result,default=str,indent=2));(p/'results.json').write_text(json.dumps(result,default=str,indent=2))
