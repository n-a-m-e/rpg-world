import sys,sqlite3,pickle,hashlib,json,tempfile
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(next((r/'quest_bridge/src').iterdir())/'src'),str(r/'replan/popsim-main/src'),str(r/'retest/src/Maxim-main/src'),str(r/'retest/src/Caerness-master'),str(r/'retest/src/Aevum-main/src')]
from questless.sim.ledger import Asset
from questless.contracts.model import Status
from popsim.resources import Economy
from popsim.primitives import available
from maxim.decisions.nac import NAc
from engine import simulation
from aevum.character.decision import score_self_directed_action
sha=lambda b:hashlib.sha256(b).hexdigest()
f=Path(sys.argv[1])
with sqlite3.connect(f) as c:
 before=sha('\n'.join(c.iterdump()).encode());day,payload,mem,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert day==simulation.current_day(c);assert sha(mem)==h
 d,b,h=c.execute('select * from integration_questless').fetchone();assert d==day and sha(b)==h
 board,tracker,ledger,npcs,stats=pickle.loads(b);ledger.check_conservation();assert board.contracts['C-0001'].status==Status.FULFILLED
 d,b,h=c.execute('select * from integration_popsim').fetchone();assert d==day and sha(b.encode())==h;e=Economy(**json.loads(b));balances={}
 for i in (113,114):
  cash,owner,loc=c.execute('select cash,owner_actor_id,location_id from civilian_enterprises where id=?',(i,)).fetchone();stock=c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0];assert cash==ledger.balance(str(i),Asset.COIN) and stock==ledger.balance(str(i),Asset.FOOD);balances[i]=dict(cash=cash,stock=stock,owner=owner,location=loc)
 assert e.holdings['food:113']['quantity']==balances[113]['stock'];assert available(e,'food:113')==balances[113]['stock'];assert e.positions['645']['node']==str(balances[113]['location'])
 for i in (113,114):
  assert e.holdings[f'food:{i}']['quantity']==balances[i]['stock']
  assert e.positions[str(balances[i]['owner'])]['node']==str(balances[i]['location'])
 atick,snap,ah=c.execute('select tick,snapshot,sha256 from integration_aeon').fetchone();assert sha(snap.encode())==ah and atick==c.execute('select tick from integration_clock').fetchone()[0]
 rng,rh=c.execute('select state,sha256 from integration_aeon_rng').fetchone();assert sha(rng.encode())==rh
 import subprocess
 x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(snap),rng=json.loads(rng),tick=atick)),text=True));assert not x['results'];assert x['snapshot']==json.loads(snap);assert x['rng']==json.loads(rng)
 memories={}
 with tempfile.TemporaryDirectory() as tmp:
  for actor,blob,h in c.execute('select actor_id,memory,sha256 from integration_actor_memory'):
   assert sha(blob)==h;path=Path(tmp)/f'{actor}.json';path.write_bytes(blob);n=NAc();n.load(str(path),apply_decay=False);memories[actor]=h
   if actor==645:assert abs(n.get_links_for_event('meal:645')[0].predicted_value-.9296199014693974)<1e-8
 assert 645 in memories;assert before==sha('\n'.join(c.iterdump()).encode());assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 actor,ad,at,ab,ah=c.execute('select * from integration_aevum').fetchone()
 assert actor==balances[113]['owner'] and ad==day and at==c.execute('select tick from integration_clock').fetchone()[0] and sha(ab.encode())==ah
 ch=json.loads(ab)
 acts=[{'name':'contract','action_type':'train','satisfies':{'hunger':40}},{'name':'family','action_type':'family_duty','satisfies':{'family_responsibility':40}}]
 scores={a['name']:score_self_directed_action(ch,{'day':day,'hour':0},a)['score'] for a in acts}
 assert before==sha('\n'.join(c.iterdump()).encode())
 result=dict(scores=scores,actor=actor,day=day,balances=balances,available=available(e,'food:113'),memory_owners=list(memories),next_contract=board.next_id,sql_hash=before,restored=['Caerness','Questless','PopSim','Maxim','Aevum'],aevum='restored and scored',new_contract=False)
 print(json.dumps(result,indent=2));(p/'restore.json').write_text(json.dumps(result,indent=2))
