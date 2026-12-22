import sys,os,sqlite3,json
from pathlib import Path
p=Path(__file__).parent;r=p.parent/'retest/src';q=next((p/'src').iterdir());sys.path[:0]=[str(r/'Caerness-master'),str(q/'src')]
from engine import db,simulation,opportunity
from questless import Simulation
out={}
for branch in ['fulfilled','shortfall']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 source=p.parent/('buyer_response' if branch=='fulfilled' else 'loyalty')/'loyalty.db'
 with sqlite3.connect(source) as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  qty=c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=109').fetchone()[0];gap=max(0,5-qty);day=simulation.current_day(c)
  s=Simulation.from_scenario(q/'scenarios/baseline.toml');s.step(14)
  if gap:s.shock('site_output',1-gap/ (5/0.6),25,'external shortage','farms')
  ids=s.step(25);posted=[]
  for cid in ids:
   ct=s.contract(cid)
   if str(ct.good)!='food' or str(ct.status)!='open':continue
   pid=opportunity.create_proposal(c,142,'commission','trade',f'Food procurement {cid}',target_actor_id=99,metadata={'external_contract':cid,'quantity':ct.qty,'reward':ct.reward});posted.append(dict(id=cid,qty=ct.qty,reward=ct.reward,proposal=pid,status=str(ct.status)))
  s.save(p/(branch+'.quest'));assert Simulation.load(p/(branch+'.quest')).summary()['state_hash']==s.summary()['state_hash']
  out[branch]=dict(day=day,qty=qty,gap=gap,contracts=len(ids),food=posted,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
 print(branch,out[branch],flush=True)
(p/'results.json').write_text(json.dumps(out,indent=2))
