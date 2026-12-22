import sys,sqlite3,pickle,hashlib,json
from pathlib import Path
p=Path(__file__).parent;sys.path.insert(0,str(next((p.parent/'quest_bridge/src').iterdir())/'src'))
from questless.sim.ledger import Asset
from questless.contracts.model import Status
with sqlite3.connect(p/'continuous.db') as c:
 d,b,h=c.execute('select * from integration_questless').fetchone();assert hashlib.sha256(b).hexdigest()==h
 board,tracker,ledger,npcs,stats=pickle.loads(b);ct=board.contracts['C-0001'];assert ct.status==Status.FULFILLED;assert board.next_id==2;assert d==ct.closed_tick==c.execute('select day from integration_checkpoint').fetchone()[0];ledger.check_conservation();assert not board.live()
 for i in (113,114):
  assert ledger.balance(str(i),Asset.COIN)==c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0]
  assert ledger.balance(str(i),Asset.FOOD)==c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]
 print('fresh process restored fulfilled board, next id, need history, ledger and calendar; snapshot bytes',len(b))
