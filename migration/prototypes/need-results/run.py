import sys,sqlite3,json
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent;q=next((r/'quest_bridge/src').iterdir());sys.path.insert(0,str(q/'src'))
from questless.contracts.needs import NeedTracker
from questless.sim.ledger import Asset,Ledger
from questless.contracts.engine import ContractBoard,ContractTickReport
from questless.contracts.validation import check_board
from questless.sim.entities import ESCROW
with sqlite3.connect(r/'unified_settlement/continuous.db') as c:
 d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];price=c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]
 def balance(i):return dict(coin=int(c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0]),food=int(c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]))
 balances={str(i):balance(i) for i in (seller,buyer)}
# Project actual holdings; target five is inherited policy, not observed physiological need.
ledger=Ledger();ledger.open_account(ESCROW,{}); 
for i,b in balances.items():ledger.open_account(i,{Asset(k):v for k,v in b.items()})
ledger.seal();b=balances[str(buyer)];gap=max(0,5-b['food']);affordable=int(b['coin']//price);unaffordable=max(0,gap-affordable);unfilled=max(0,min(gap,affordable)-balances[str(seller)]['food']);rec=N(unmet={Asset.FOOD:gap},unfilled={Asset.FOOD:unfilled},unaffordable={Asset.FOOD:unaffordable});npc=N(id=str(buyer),account=str(buyer),site_account=str(buyer),history=[rec],traits=N(patience=2));w=N(tick=d,npcs={npc.id:npc},npcs_in_order=lambda:[npc],stats=[N(market={},produced_by_site={})],config=N(contracts=N(transport_backlog_days=2,max_open=10)),ledger=ledger);tracker=NeedTracker();tracker.update(w);board=ContractBoard();check_board(w,board);assert not tracker.persistent(w);out=dict(day=d,balances=balances,price=price,target=5,gap=gap,affordable=affordable,unfilled=unfilled,poverty_days=dict(tracker.poverty_days),persistent_needs=len(tracker.persistent(w)),board_invariants=True);print(json.dumps(out,indent=2));(p/'results.json').write_text(json.dumps(out,indent=2))
