import sys,sqlite3,json
from pathlib import Path
p=Path(__file__).parent; b=p.parent/'quest_compete'; q=next((p.parent/'quest_bridge/src').iterdir());sys.path.insert(0,str(q/'src'))
from questless import Simulation
out={}
for branch in ['equal','urgent']:
 dest=p/(branch+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(b/(branch+'.db')) as a,sqlite3.connect(dest) as c:a.backup(c)
 s=Simulation.load(b/(branch+'.quest'))
 with sqlite3.connect(dest) as c:
  def inspect():
   return c.execute("select id,status,json_extract(metadata_json,'$.external_contract') from opportunity_proposals where json_extract(metadata_json,'$.external_contract') is not null order by id").fetchall()
  before=inspect();changes=[]
  def reconcile():
   n=0
   for pid,status,cid in inspect():
    external=str(s.contract(cid).status)
    if status=='draft' and external!='open':
     # Retire stale draft, not the completed agreement.
     c.execute("update opportunity_proposals set status='expired' where id=? and status='draft'",(pid,));changes.append([pid,cid,external]);n+=1
   return n
  first=reconcile();second=reconcile();after=inspect();assert second==0
  assert all(str(s.contract(cid).status)=='open' for _,status,cid in after if status=='draft')
  assert [(i,st,k) for i,st,k in before if st=='fulfilled']==[(i,st,k) for i,st,k in after if st=='fulfilled']
  out[branch]=dict(before=before,after=after,changes=changes,first=first,second=second,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
