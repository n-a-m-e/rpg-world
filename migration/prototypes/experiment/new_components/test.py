import sys,glob,sqlite3,os,json,random,dataclasses
from pathlib import Path
p=Path(__file__).parent
sys.path[:0]=['/mnt/data/newtests/Caerness-master',glob.glob('/tmp/rpgtest/everfeld-*')[0]]
from engine import db,simulation,civilian,agriculture,merchant,belief
from everfeld.knowledge import PriceBelief,ask_price
from everfeld.dungeons import generate_dungeon_instance,DungeonTheme,DungeonDifficulty
out=[]
for name,samples in [('low',[3]*8),('high',[12]*8)]:
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect('/mnt/data/chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 rng=random.Random(42);b=PriceBelief('test-charcoal',4,8)
 for s in samples:b.observe_price(s,rng)
 price=ask_price(b,'round',rng,allow_typo=False)[0]
 with db.connect() as c:
  ent=c.execute("select id,location_id,cash from civilian_enterprises where name='Test charcoal workshop'").fetchone();stock=c.execute("select s.id,s.quantity,s.good_id from commercial_stock s join market_goods g on g.id=s.good_id where s.enterprise_id=? and g.good_key='test-charcoal'",(ent[0],)).fetchone();buyer=civilian.create_enterprise(c,'Test buyer','merchant_house',location_id=ent[1],cash=100);offer=merchant.create_trade_offer(c,ent[0],stock[0],2,price);contract=merchant.create_trade_contract(c,buyer,offer,2);merchant.dispatch_trade_contract(c,contract);b.record_sale(price)
  d=generate_dungeon_instance('test-vault',DungeonTheme.EMBER_VAULT,DungeonDifficulty.NORMAL,42,simulation.current_day(c),['99']); layout={'rooms':[dataclasses.asdict(x) for x in d.rooms],'traps':len(d.traps),'chests':len(d.chests)}
  loc=c.execute("insert into locations(name,kind,parent_location_id,notes) values(?,?,?,?)",('Test vault','site',ent[1],json.dumps(layout,default=str))).lastrowid
  eid=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'discovery','Test vault discovered',json.dumps({'location':loc}),source_actor_id=99,visibility='private'));cid=belief.ensure_claim(c,'test-vault','A vault exists nearby',authoritative_event_id=eid);ev=belief.add_claim_evidence(c,cid,evidence_kind='observation',summary='Vault observed',reliability=1.);bs=belief.observe_claim(c,99,cid,ev)
  out.append(dict(branch=name,price=price,midpoint=b.midpoint(),cash=list(c.execute('select cash from civilian_enterprises where id in (?,?) order by id',(ent[0],buyer))),status=c.execute('select status from merchant_trade_contracts where id=?',(contract,)).fetchone()[0],rooms=len(d.rooms),traps=len(d.traps),chests=len(d.chests),location=loc,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall())))
(p/'results.json').write_text(json.dumps(out,indent=2,default=list));print(out)
