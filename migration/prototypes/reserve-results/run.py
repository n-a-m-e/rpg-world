import sys,os,sqlite3,json,hashlib
from pathlib import Path
from types import SimpleNamespace as N
from dataclasses import asdict
p=Path(__file__).parent;r=p.parent;q=next((r/'quest_bridge/src').iterdir());sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(q/'src')]
from engine import db,simulation,merchant
from questless.contracts.needs import NeedTracker
from questless.contracts.engine import ContractBoard,ContractTickReport
from questless.contracts.validation import check_board
from questless.contracts.provenance import verify
from questless.sim.ledger import Asset,Ledger
from questless.sim.entities import ESCROW,TOWN,OUTSIDE,Profession
import tempfile, pickle
from questless.contracts.model import Status
from unittest.mock import patch
sys.path[:0]=[str(r/"retest/src/Aevum-main/src"),str(r/"retest/src/Maxim-main/src")]
from aevum.character.decision import score_self_directed_action
from maxim.decisions.nac import NAc,Valence
out={}
sys.path.insert(0,str(r/"replan/popsim-main/src"))
from popsim.planning import BoundedPlanner,PerceivedState
from popsim.people import new_person,goal
from engine import health
from reserve import reserve
for blocked in (True,):
 f=Path(sys.argv[1])
 if not f.exists():
  with sqlite3.connect(r/'unified_settlement/continuous.db') as a,sqlite3.connect(f) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(f)
 with db.connect() as c:
  c.execute('begin immediate')
  if c.execute("select 1 from integration_receipts where event_key='contract-replay:303'").fetchone():sys.exit(0)
  d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];price=int(c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]);ids=list(map(str,[seller,buyer]))
  def balances():return {str(i):dict(coin=int(c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0]),food=int(c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0])) for i in (seller,buyer)}
  owner=c.execute("select owner_actor_id from civilian_enterprises where id=?",(seller,)).fetchone()[0]; assert owner==645
  before=balances();ledger=Ledger()
  for i in (ESCROW,TOWN,OUTSIDE):ledger.open_account(i,{})
  for i,b in before.items():ledger.open_account(i,{Asset(k):v for k,v in b.items()})
  ledger.seal();npc=[N(id=i,account=i,site_account=i,history=[],traits=N(patience=2,stock_days=6),profession=Profession.MERCHANT,guild_id=None,name=i) for i in ids];tracker=NeedTracker();board=ContractBoard();cfg=N(transport_backlog_days=2,max_open=10,max_new_per_tick=2,npc_premium=1.,town_max_share=1.,urgency_step=0.,max_urgency=1.,min_reward=1,deadline_days=7,caravan_days=1,resolve_days=2,cooldown_days=2)
  blank=N(market={Asset.FOOD:N(unfilled=0)},produced_by_site={},produced={},prices={Asset.FOOD:price});w=N(tick=d,npcs={n.id:n for n in npc},npcs_in_order=lambda:npc,npcs_by_profession=lambda x:[],stats=[blank]*(d+1),config=N(contracts=cfg,professions={Profession.MERCHANT:N(equipment=None,crafts_per_day=0)},needs=N(food_per_day=1)),ledger=ledger,needs=tracker,guilds={},modifiers=N(shocks=[]),unit_price=lambda g:price,state_hash=lambda:hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest());reports=[]
  # Two synthetic market observations, not actual elapsed campaign days.
  for tick in (d,d+1):
   if tick>d: simulation.advance_connection(c,1); assert simulation.current_day(c)==tick
   current=balances()
   w.tick=tick;gap=max(0,6-current[ids[1]]['food']);unfilled=min(gap,current[ids[1]]['coin']//price) if blocked else 0
   for n in npc:n.history.append(N(unmet={Asset.FOOD:gap if n.id==ids[1] else 0},unfilled={Asset.FOOD:unfilled if n.id==ids[1] else 0},unaffordable={},produced={},idle=0))
   stat=N(market={Asset.FOOD:N(unfilled=unfilled)},produced_by_site={},produced={},prices={Asset.FOOD:price});w.stats=w.stats[:tick]+[stat];tracker.update(w);report=ContractTickReport();board.generate(w,report);check_board(w,board);reports.append(asdict(report))
  result=dict(before=before,reports=reports,contracts=[],day=simulation.current_day(c),before_settlement=balances()); assert balances()==before
  if blocked:
   assert len(board.contracts)==1;ct=next(iter(board.contracts.values()));assert not verify(w,ct);char={"needs":{"hunger":80,"family_responsibility":50},"traits":{"rule_obedience":0},"activity_preferences":{"train":57,"family_duty":50},"recent_actions":[]}; acts=[{"name":"contract","action_type":"train","satisfies":{"hunger":40}},{"name":"family","action_type":"family_duty","satisfies":{"family_responsibility":40}}]; scores={a["name"]:score_self_directed_action(char,{"day":w.tick,"hour":10},a)["score"] for a in acts}; assert max(scores,key=scores.get)=="contract"; result["scores"]=scores; result['actor']=owner; assert c.execute('select current_location_id from actors where id=?',(owner,)).fetchone()[0]==c.execute('select location_id from civilian_enterprises where id=?',(seller,)).fetchone()[0]; e,reservation=reserve(c,owner,seller,buyer,ct,w.tick,before);result["popsim"]=reservation;board.accept(w,ct.id,ids[0]);
   # Trusted local snapshot of native objects; no independent world simulation.
   snapshot=pickle.dumps((board,tracker,ledger,npc,w.stats),protocol=4);c.execute('create table if not exists integration_questless(day integer primary key, snapshot blob, sha256 text)');c.execute('insert into integration_questless values(?,?,?)',(w.tick,snapshot,hashlib.sha256(snapshot).hexdigest()));saved,h=c.execute('select snapshot,sha256 from integration_questless').fetchone();assert hashlib.sha256(saved).hexdigest()==h;board,tracker,ledger,npc,stats=pickle.loads(saved);w.ledger=ledger;w.needs=tracker;w.npcs={n.id:n for n in npc};w.stats=stats;ct=board.contracts[ct.id];assert ct.status==Status.ACCEPTED;check_board(w,board);assert not verify(w,ct);result['accepted_board_restored']=True;board.fulfil(w,ct.id,ids[0]);check_board(w,board);snapshot=pickle.dumps((board,tracker,ledger,npc,w.stats),protocol=4);c.execute("update integration_questless set snapshot=?,sha256=?",(snapshot,hashlib.sha256(snapshot).hexdigest()));assert ct.reward==ct.qty*price
   cid=merchant.create_trade_contract(c,buyer,offer,ct.qty,metadata={'questless_contract':ct.id});merchant.dispatch_trade_contract(c,cid);assert c.execute('select status from merchant_trade_contracts where id=?',(cid,)).fetchone()[0]=='fulfilled';
   if len(sys.argv)>2:os._exit(76)
   c.execute("update enterprise_accounts set created_at=? where source_kind='merchant_contract' and source_id=?",(f'campaign-day-{w.tick}',cid));after=balances();e.holdings[f"food:{seller}"]["quantity"]=after[str(seller)]["food"];e.reservations.clear();result["popsim"]["released"]=True;result["popsim"]["final_stock"]=e.holdings[f"food:{seller}"]["quantity"];assert after=={i:{k:ledger.balance(i,Asset(k)) for k in ('coin','food')} for i in ids};result.update(contracts=[asdict(ct)],native_contract=cid,after=after,escrow=ledger.balance(ESCROW,Asset.COIN));original=c.execute('select sha256 from integration_checkpoint').fetchone()[0]; existing=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(owner,)).fetchone(); blob=existing[0] if existing else None; assert not existing or hashlib.sha256(blob).hexdigest()==existing[1]
   with tempfile.TemporaryDirectory() as tmp:
    mf=Path(tmp)/'memory.json';t=float(w.tick*86400);
    if blob: mf.write_bytes(blob)
    with patch('maxim.decisions.nac.time.time',return_value=t),patch('maxim.decisions.nac.time.time_ns',return_value=int(t*1e9)):
     n=NAc();
     if blob: n.load(str(mf),apply_decay=False)
     result['learning']=n.observe(event_type='social',event_signature='procurement:C-0001',outcome_type='result',outcome_signature='fulfilled',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value;n.get_links_for_event('procurement:C-0001')[0].last_observed=t;n.save(str(mf),overwrite=True);blob=mf.read_bytes();n2=NAc();n2.load(str(mf),apply_decay=False);assert n2.get_links_for_event('procurement:C-0001')[0].predicted_value==result['learning']
   c.execute('insert or replace into integration_actor_memory values(?,?,?)',(owner,blob,hashlib.sha256(blob).hexdigest())); assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==original; result['investigator_unchanged']=True; result['memory_owner']=owner;s['contract_fixture_test']=result;s['current_projection']['economic_projection']=after;s['current_projection']['plan_status']='invalidated: inventory changed'
  else:assert not board.contracts;result['after']=balances()
  s['contract_clock_test']=result;s['day']=d+1;s['current_projection']={'day':d+1,'economic_projection':balances(),'plan_status':'invalidated','memory_status':'historical; not advanced','location_status':'requires refresh'};c.execute('update integration_checkpoint set day=?,payload=?',(d+1,json.dumps(s,default=str)));c.execute('update world_state set updated_at=?',(f'campaign-day-{d+1}',));c.execute('update process_execution_log set created_at=? where day=?',(f'campaign-day-{d+1}',d+1));c.execute('insert into integration_receipts values(?,?,?)',('contract-replay:303',d+1,'contract'));c.commit();assert simulation.current_day(c)==d+1
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();out[str(blocked)]=result
(p/'results.json').write_text(json.dumps(out,default=str,indent=2));print(json.dumps(out,default=str))
