import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import score_named_actions
from rpg_world.characters import restore_memory
from rpg_world.state import sha, verify_checkpoint, digest,historical_popsim_snapshot,historical_aevum_snapshot,historical_aeon_snapshot
from rpg_world.upstream import historical_aeon_worker
from rpg_world.economy import load_historical_board, procurement_balances
from rpg_world.upstream import plan_source
from contextlib import closing
import sys,sqlite3,pickle,hashlib,json,tempfile
from pathlib import Path
import argparse
PROFILES = {'306-action-results': {'available': 8, 'memory': {'meal:645': 0.72649592}, 'tick_offset': 1, 'default_db': None}, '307-action': {'available': 7, 'memory': {'meal:645': 0.7647864912}, 'tick_offset': None, 'default_db': None}, '308-action': {'available': 6, 'memory': {'meal:645': 0.797716382432}, 'tick_offset': None, 'default_db': None}, 'cross-day-results': {'available': 9, 'memory': {'meal:645': 0.681972}, 'tick_offset': 0, 'default_db': None}, 'feed-recovery-results': {'available': 11, 'memory': {'procurement:C-0001': 0.57, 'meal:645': 0.57}, 'tick_offset': 0, 'default_db': 'b.db'}, 'investigate-action': {'available': 8, 'memory': {'meal:645': 0.72649592}, 'tick_offset': None, 'default_db': None}, 'nextday-results': {'available': 10, 'memory': {'procurement:C-0001': 0.57, 'meal:645': 0.6302}, 'tick_offset': 0, 'default_db': 'meal.db'}, 'scarcity': {'available': None, 'memory': {'meal:645': 0.9181626761272063}, 'tick_offset': None, 'default_db': None}, 'scheduler-results': {'available': None, 'memory': {'meal:645': 0.9048403210781468}, 'tick_offset': None, 'default_db': None}}
PROFILES.update({'purchase-close': {'available': None, 'memory': {'meal:645': .9296199014693974}, 'tick_offset': None, 'default_db': None}, 'unified-five-restore': {'available': 10, 'memory': {'procurement:C-0001': .57}, 'tick_offset': 0, 'default_db': '../unified_motivation/world.db'}})
PROFILES['all-restore-results'] = {'available': 10, 'memory': {'procurement:C-0001': .57}, 'tick_offset': 0, 'default_db': '../unified_reservation_restore/world.db'}
PROFILES['feedback-results'] = dict(PROFILES['nextday-results'], default_db='../unified_nextday/meal.db')
parser=argparse.ArgumentParser(description="Historical checkpoint verification; trusted databases only (pickle).")
parser.add_argument('profile', choices=[*PROFILES,'reserve-board-reload'])
parser.add_argument('--legacy-root', type=Path)
parser.add_argument('--sources', type=Path, help='Reviewed source root for reserve-board-reload')
parser.add_argument('--provenance', type=Path, help='Declared checkout provenance JSON for reserve-board-reload')
parser.add_argument('--db', type=Path)
parser.add_argument('--aeon-worker', type=Path, help='Historical Aeon RNG worker for purchase-close')
parser.add_argument('--output', type=Path, required=True)
args=parser.parse_args()
if not __debug__:parser.error('Assertions must be enabled')
if args.profile=='reserve-board-reload':
 if not all((args.sources,args.provenance,args.db)):
  parser.error('reserve-board-reload requires --sources, --provenance and --db')
 sources=args.sources.resolve(strict=True)
 checkout,declared=plan_source(sources,'questless-*','src',json.loads(args.provenance.read_text()))
 dbpath=args.db.resolve(strict=True)
 output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
 with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)) as c:
  before=digest(c)
  (output/'source-manifest.json').write_text(json.dumps(dict(source=declared,
      input_sql_digest=before,profile=args.profile,qualified=False),indent=2))
  sys.path.insert(0,str(checkout))
  from questless.sim.ledger import Asset
  from questless.contracts.model import Status
  day=c.execute('select day from integration_checkpoint').fetchone()[0]
  (board,tracker,ledger,npcs,stats),size=load_historical_board(c,day)
  ct=board.contracts['C-0001']
  assert ct.status==Status.FULFILLED and board.next_id==2 and day==ct.closed_tick
  ledger.check_conservation();assert not board.live()
  balances=procurement_balances(c,(113,114),policy='raw')
  for i in (113,114):
   assert ledger.balance(str(i),Asset.COIN)==balances[str(i)]['coin']
   assert ledger.balance(str(i),Asset.FOOD)==balances[str(i)]['food']
  assert digest(c)==before
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
  assert not c.execute('pragma foreign_key_check').fetchall()
  result=dict(day=day,closed_tick=ct.closed_tick,contract='C-0001',status='fulfilled',
      next_id=board.next_id,live_contracts=False,balances=balances,
      snapshot_bytes=size,sql_digest=before,qualified=False)
 (output/'results.json').write_text(json.dumps(result,indent=2))
 print(json.dumps(result,indent=2));sys.exit(0)
if args.legacy_root is None:parser.error('--legacy-root required for this profile')
profile=PROFILES[args.profile]
r=args.legacy_root
p=r/args.profile
sys.path[:0]=[str(next((r/'quest_bridge/src').iterdir())/'src'),str(r/'replan/popsim-main/src'),str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
from questless.sim.ledger import Asset
from questless.contracts.model import Status
from popsim.resources import Economy
from popsim.primitives import available
from maxim.decisions.nac import NAc
from engine import simulation
from aevum.character.decision import score_self_directed_action
f=args.db or (p/profile['default_db'] if profile['default_db'] else None)
if f is None or not f.is_file(): parser.error('existing database required')
with sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True) as c:
 before=sha('\n'.join(c.iterdump()).encode());day,payload,mem=verify_checkpoint(c,simulation.current_day(c))
 (board,tracker,ledger,npcs,stats),_=load_historical_board(c,day);ledger.check_conservation();assert board.contracts['C-0001'].status==Status.FULFILLED
 e=historical_popsim_snapshot(c,day,Economy);balances={}
 for i in (113,114):
  cash,owner,loc=c.execute('select cash,owner_actor_id,location_id from civilian_enterprises where id=?',(i,)).fetchone();stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0];assert cash==ledger.balance(str(i),Asset.COIN) and stock==ledger.balance(str(i),Asset.FOOD);balances[i]=dict(cash=cash,stock=stock,owner=owner,location=loc)
 assert e.holdings['food:113']['quantity']==balances[113]['stock'];assert available(e,'food:113')==(balances[113]['stock'] if profile['available'] is None else profile['available']);assert e.positions['645']['node']==str(balances[113]['location'])
 if args.profile == 'purchase-close':
  for i in (113,114):
   assert e.holdings[f'food:{i}']['quantity']==balances[i]['stock']
   assert e.positions[str(balances[i]['owner'])]['node']==str(balances[i]['location'])
  atick,snap,rng=historical_aeon_snapshot(c,expected_tick=c.execute('select tick from integration_clock').fetchone()[0])
  worker=args.aeon_worker or r/'unified_aeon_rng/worker.py'
  x=historical_aeon_worker(worker,snap,rng,atick);assert not x['results'];assert x['snapshot']==snap;assert x['rng']==rng
 memories={}
 with tempfile.TemporaryDirectory() as tmp:
  for actor,blob,h in c.execute('select actor_id,memory,sha256 from integration_actor_memory'):
   path=Path(tmp)/f'{actor}.json';n=restore_memory(NAc,(blob,h),path);memories[actor]=h
   if actor==645:
    if args.profile == 'feedback-results': meal=n.get_links_for_event('meal:645')[0].predicted_value
    for event,expected in profile['memory'].items():assert abs(n.get_links_for_event(event)[0].predicted_value-expected)<1e-8
 assert 645 in memories;assert before==sha('\n'.join(c.iterdump()).encode());assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 if args.profile == 'all-restore-results':
  result=dict(day=day,balances=balances,available=available(e,'food:113'),memory_owners=list(memories),next_contract=board.next_id,sql_hash=before,restored=['Caerness','Questless','PopSim','Maxim'],aevum='imported only; no persisted motivations',new_contract=False)
 else:
  expected_tick=c.execute('select tick from integration_clock').fetchone()[0] if profile['tick_offset'] is None else day*48+profile['tick_offset']
  actor,ad,at,ch,ah=historical_aevum_snapshot(c,day,expected_tick=expected_tick)
  assert actor==balances[113]['owner']
  if args.profile == 'feedback-results':
   import copy
   acts=[{'name':'prepare','action_type':'prepare','satisfies':{'hunger':23}},{'name':'alternative','action_type':'alternative','satisfies':{'hunger':23}}]
   def evaluate(expectation):
    character=copy.deepcopy(ch)
    character['activity_preferences'].update(prepare=expectation*100,alternative=60)
    scores=score_named_actions(score_self_directed_action, character, lambda: {'day':day,'hour':0}, acts)
    return dict(expectation=expectation,scores=scores,selected=max(scores,key=scores.get))
   result=dict(day=day,actor=actor,baseline=evaluate(.5),after_first=evaluate(.57),restored=evaluate(meal),sql_hash=before)
   assert result['baseline']['selected']=='alternative' and result['restored']['selected']=='prepare',result
  else:
   acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
   scores=score_named_actions(score_self_directed_action, ch, lambda: {'day':day,'hour':0}, acts)
   result=dict(scores=scores,actor=actor,day=day,balances=balances,available=available(e,'food:113'),memory_owners=list(memories),next_contract=board.next_id,sql_hash=before,restored=['Caerness','Questless','PopSim','Maxim','Aevum'],aevum='restored and scored',new_contract=False)
 assert before==sha('\n'.join(c.iterdump()).encode())
 print(json.dumps(result,indent=2));args.output.write_text(json.dumps(result,indent=2))
