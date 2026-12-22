import sys,os,sqlite3,json,hashlib,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent;q=next((r/'quest_bridge/src').iterdir());sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(q/'src')]
from engine import db,simulation,merchant
from questless.sim.ledger import Ledger,Asset

def act(f,approved,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(f)
 with db.connect() as c:
  c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);key='council-settlement:302'
  if c.execute('select 1 from integration_receipts where event_key=?',(key,)).fetchone():return
  seller,buyer,offer=s['trade_fixture'];ids=[seller,buyer]
  def balances():return {str(i):{'coin':int(c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0]),'food':int(c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0])} for i in ids}
  before=balances();ledger=Ledger()
  for i,b in before.items():ledger.open_account(i,{Asset(k):v for k,v in b.items()})
  ledger.seal();vote=json.loads(subprocess.check_output([sys.executable,str(r/'unified_politics/worker.py'),'vote','142','645','140','yes' if approved else 'no','yes','no']));price=int(c.execute('select unit_price from merchant_trade_offers where id=?',(offer,)).fetchone()[0]);qty=min(max(0,5-before[str(buyer)]['food']),before[str(seller)]['food'],before[str(buyer)]['coin']//price);cid=None
  if vote=='adopted' and qty:
   ledger.transfer(str(buyer),str(seller),Asset.COIN,qty*price,tick=d,reason=key);ledger.transfer(str(seller),str(buyer),Asset.FOOD,qty,tick=d,reason=key)
   cid=merchant.create_trade_contract(c,buyer,offer,qty,metadata={'council_receipt':key});merchant.dispatch_trade_contract(c,cid);assert c.execute('select status from merchant_trade_contracts where id=?',(cid,)).fetchone()[0]=='fulfilled'
   if crash:os._exit(75)
   c.execute("update enterprise_accounts set created_at=? where source_kind='merchant_contract' and source_id=?",(f'campaign-day-{d}',cid))
  after=balances();assert after=={str(i):{k:ledger.balance(str(i),Asset(k)) for k in ['coin','food']} for i in ids};assert all(sum(b[k] for b in before.values())==sum(b[k] for b in after.values()) for k in ['coin','food'])
  result=dict(day=d,vote=vote,quantity=qty if cid else 0,contract=cid,before=before,after=after,price=price);s['settlement']=result;s['current_projection']['plan_status']='invalidated: inventory changed' if cid else 'invalidated: council rejected';s['current_projection']['economic_projection']=after;c.execute('insert into integration_receipts values(?,?,?)',(key,d,'council_settlement'));c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.commit()
def snap(f):
 with sqlite3.connect(f) as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();h=hashlib.sha256();
  for line in c.iterdump():h.update(line.encode());h.update(b'\n')
  return h.hexdigest()
if len(sys.argv)>1:act(Path(sys.argv[1]),True,len(sys.argv)>2);sys.exit()
fs=[p/(x+'.db') for x in ['continuous','recovered','rejected']]
for f in fs:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_exit/continuous.db') as a,sqlite3.connect(f) as b:a.backup(b)
before=snap(fs[1]);act(fs[0],True);assert subprocess.run([sys.executable,__file__,str(fs[1]),'crash']).returncode==75;assert snap(fs[1])==before;subprocess.run([sys.executable,__file__,str(fs[1])],check=True);h=snap(fs[0]);assert h==snap(fs[1]);act(fs[1],True);assert h==snap(fs[1]);act(fs[2],False)
out={}
for f in fs:
 with sqlite3.connect(f) as c:out[f.stem]=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['settlement']
out.update(rollback=True,full_sql_equal=True,duplicate_noop=True,sha256=h);(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
