import sys,os,sqlite3,json,hashlib,subprocess
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';sys.path[:0]=[str(r/'Caerness-master'),str(r/'Maxim-main/src'),str(r/'Aevum-main/src')];dest=p/'world.db';os.environ['CAERNESS_DB_PATH']=str(dest)
from engine import db,simulation,merchant,civilian,agriculture
from maxim.decisions.nac import NAc
from maxim.decisions.nac import Valence
from hashlib import sha256
if len(sys.argv)>1:
 mode=sys.argv[1]
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);seller,buyer,offer=s['trade_fixture'];c.execute('insert into integration_receipts values(?,?,?)',('purchase:294',d,'purchase'))
  cid=merchant.create_trade_contract(c,buyer,offer,2);merchant.dispatch_trade_contract(c,cid)
  if mode=='trade':os._exit(71)
  (p/'input.json').write_bytes(blob);n=NAc();n.load(str(p/'input.json'),apply_decay=False);v=n.observe(event_type='social',event_signature='purchase:294',outcome_type='result',outcome_signature='fulfilled',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value;n.save(str(p/'output.json'),overwrite=True);blob=(p/'output.json').read_bytes();s['purchase']={'contract':cid,'expectation':v};c.execute('update integration_checkpoint set payload=?,memory=?,sha256=? where id=1',(json.dumps(s),blob,sha256(blob).hexdigest()))
  if mode=='memory':os._exit(72)
  c.commit()
 sys.exit(0)
dest.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'checkpoint_atomic/world.db') as a,sqlite3.connect(dest) as b:a.backup(b)
with db.connect() as c:
 d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);loc=s['location'];seller=civilian.create_enterprise(c,'Integration grain supplier','merchant_house',location_id=loc,cash=0,owner_actor_id=645);buyer=civilian.create_enterprise(c,'Integration grain buyer','merchant_house',location_id=loc,cash=16,owner_actor_id=142);stock=agriculture._stock_upsert(c,seller,loc,2,20,d);offer=merchant.create_trade_offer(c,seller,stock,20,2);s['trade_fixture']=[seller,buyer,offer];c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),))
def snapshot():
 with db.connect() as c:
  d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert d==simulation.current_day(c);assert sha256(blob).hexdigest()==h;s=json.loads(raw);a,b,o=s['trade_fixture'];return dict(day=d,cash=[c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0] for x in (a,b)],stock=[c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0] for x in (a,b)],contracts=c.execute('select count(*) from merchant_trade_contracts where offer_id=?',(o,)).fetchone()[0],receipts=c.execute("select count(*) from integration_receipts where event_key='purchase:294'").fetchone()[0],payload_hash=sha256(raw.encode()).hexdigest(),memory_hash=h,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
base=snapshot();out=[]
for mode in ['trade','memory','commit','commit']:
 ret=subprocess.run([sys.executable,__file__,mode],capture_output=True,text=True);state=snapshot();out.append(dict(mode=mode,exit=ret.returncode,state=state,stderr=ret.stderr));print(mode,ret.returncode,state,ret.stderr,flush=True)
assert out[0]['exit']==71 and out[1]['exit']==72 and out[0]['state']==out[1]['state']==base
assert out[2]['exit']==0 and out[2]['state']['cash']==[4,12] and out[2]['state']['stock']==[18,2] and out[2]['state']['contracts']==1 and out[2]['state']['receipts']==1
assert out[3]['exit']!=0 and out[3]['state']==out[2]['state'];assert all(x['state']['integrity']=='ok' and x['state']['fk']==0 for x in out)
with db.connect() as c:
 blob=c.execute('select memory from integration_checkpoint').fetchone()[0];(p/'restored.json').write_bytes(blob);n=NAc();n.load(str(p/'restored.json'),apply_decay=False);assert abs(n.get_links_for_event('purchase:294')[0].predicted_value-.57)<1e-9
(p/'results.json').write_text(json.dumps(dict(baseline=base,cases=out,reload=True),indent=2))
