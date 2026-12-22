import sys,sqlite3,json,pickle,hashlib
from pathlib import Path
from types import SimpleNamespace as N
from dataclasses import asdict
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(next((r/'quest_bridge/src').iterdir())/'src'),str(r/'replan/popsim-main/src'),str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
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
sha=lambda b:hashlib.sha256(b).hexdigest()
f=p/'world.db'
if f.exists():f.unlink()
with sqlite3.connect(r/'unified_307_sync/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row
 c.execute('begin immediate');day,raw=c.execute('select day,payload from integration_checkpoint').fetchone();assert day==307
 d,b,h=c.execute('select * from integration_questless').fetchone();assert d==day and sha(b)==h;board,tracker,ledger,npcs,stats=pickle.loads(b)
 d,b,h=c.execute('select * from integration_popsim').fetchone();assert d==day and sha(b.encode())==h;e=Economy(**json.loads(b))
 actor,d,t,b,h=c.execute('select * from integration_aevum').fetchone();assert d==day and sha(b.encode())==h;ch=json.loads(b)
 def balances():return {str(i):{'coin':c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0],'food':c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]} for i in (113,114)}
 before=balances();simulation.advance_connection(c,1);day+=1;assert simulation.current_day(c)==day;assert balances()==before
 c.execute("update integration_clock set day=?,tick=?",(day,day*48+3))
 cfg=N(transport_backlog_days=2,max_open=10,max_new_per_tick=2,npc_premium=1.,town_max_share=1.,urgency_step=0.,max_urgency=1.,min_reward=1,deadline_days=7,caravan_days=1,resolve_days=2,cooldown_days=2)
 for n in npcs:
  gap=max(0,6-before[n.id]['food']);n.history.append(N(unmet={Asset.FOOD:gap},unfilled={Asset.FOOD:0},unaffordable={Asset.FOOD:gap if before[n.id]['coin']<2 else 0},produced={},idle=0))
 stats.append(N(market={Asset.FOOD:N(unfilled=0)},produced_by_site={},produced={},prices={Asset.FOOD:2}))
 w=N(tick=day,npcs={n.id:n for n in npcs},npcs_in_order=lambda:npcs,npcs_by_profession=lambda x:[],stats=stats,config=N(contracts=cfg,professions={Profession.MERCHANT:N(equipment=None,crafts_per_day=0)},needs=N(food_per_day=1)),ledger=ledger,needs=tracker,guilds={},modifiers=N(shocks=[]),unit_price=lambda g:2,state_hash=lambda:sha(json.dumps(before,sort_keys=True).encode()))
 tracker.update(w);report=ContractTickReport();board.generate(w,report);check_board(w,board);assert board.next_id==2 and not board.live()
 b=pickle.dumps((board,tracker,ledger,npcs,stats),protocol=4);c.execute('update integration_questless set day=?,snapshot=?,sha256=?',(day,b,sha(b)))
 expired=[k for k,v in e.reservations.items() if v['end']<=day*48];assert len(expired)==0
 for k in expired:del e.reservations[k]
 assert available(e,'food:113')==7
 b=json.dumps(asdict(e),sort_keys=True);c.execute('update integration_popsim set day=?,snapshot=?,sha256=?',(day,b,sha(b.encode())))
 tick=day*48+3
 snap,rng=c.execute('select snapshot,state from integration_aeon cross join integration_aeon_rng').fetchone()
 x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(snap),rng=json.loads(rng),tick=tick)),text=True));assert not x['results']
 b=json.dumps(x['snapshot'],sort_keys=True);c.execute('update integration_aeon set tick=?,snapshot=?,sha256=?',(tick,b,sha(b.encode())))
 b=json.dumps(x['rng'],sort_keys=True);c.execute('update integration_aeon_rng set state=?,sha256=?',(b,sha(b.encode())))
 initial=dict(ch['needs']);apply_awake_need_drift(ch,16);apply_sleep_need_recovery(ch,8);b=json.dumps(ch,sort_keys=True);c.execute('update integration_aevum set day=?,tick=?,snapshot=?,sha256=?',(day,day*48+3,b,sha(b.encode())))
 with tempfile.TemporaryDirectory() as tmp:
  blob,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=645').fetchone();assert sha(blob)==h;mf=Path(tmp)/'m.json';mf.write_bytes(blob);n=NAc();n.load(str(mf),apply_decay=False);learning=n.get_links_for_event('procurement:C-0001')[0].predicted_value
 result=dict(day=day,balances=before,contracts=len(board.contracts),next_id=board.next_id,live=len(board.live()),expired_reservations=expired,available=available(e,'food:113'),initial_needs=initial,final_needs=ch['needs'],memory=learning,report=asdict(report))
 s=json.loads(raw);s['day']=day;s['day307_projection']=s['current_projection'];s['current_projection']={'day':day,'economic_projection':before,'plan_status':'invalidated','memory_status':'historical; decay disabled','location_status':'requires refresh','actors':{str(i):c.execute('select current_location_id from actors where id=?',(i,)).fetchone()[0] for i in (142,645,106,209)}};s['continuation_day308']=result;c.execute('update integration_checkpoint set day=?,payload=?',(day,json.dumps(s,default=str)));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));c.commit()
 print(json.dumps(result,default=str,indent=2));(p/'results.json').write_text(json.dumps(result,default=str,indent=2))
