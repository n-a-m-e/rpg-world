import sqlite3,sys,json,hashlib,subprocess
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
from types import SimpleNamespace
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'rumor_branch/src/age-of-scribes-sse-main')]
from engine import belief
from rumor_engine import Rumor
sha=lambda x:hashlib.sha256(x.encode()).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()))
def apply(c,sender=142,recipient=645):
 day,tick=c.execute('select day,tick from integration_clock').fetchone();loc=dict(c.execute('select id,current_location_id from actors where id in (?,?)',(sender,recipient)));assert sender!=recipient and len(loc)==2 and loc[sender]==loc[recipient]
 out=[]
 for mid,payload in c.execute('select id,payload from integration_interior_maps where actor=? order by id',(sender,)).fetchall():
  key=sha(f'{mid}:{sender}:{recipient}')[:32];old=c.execute('select payload from integration_map_reports where id=?',(key,)).fetchone()
  if old:out.append(json.loads(old[0]));continue
  m=json.loads(payload);content=f'Aven reports room {m["room"]} at local coordinates {m["recorded"]}';rumor=Rumor(content,str(sender),tuple(m['recorded']),rumor_id=mid,confidence_level=.9,timestamp_created=datetime(2000,1,1)+timedelta(minutes=tick*30))
  with patch('uuid.uuid4',return_value=key):received=rumor.spread(str(sender),str(recipient),mutation_chance=0)
  cid=belief.ensure_claim(c,'map-report:'+mid,content);eid=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary=received.content,reliability=received.confidence_level,source_actor_id=sender);stance=belief.observe_claim(c,recipient,cid,eid).as_dict()
  result=dict(id=key,map=mid,sender=sender,recipient=recipient,day=day,tick=tick,location=loc[sender],content=received.content,confidence=received.confidence_level,heard_by=sorted(received.heard_by),depth=received.spread_count,claim=cid,belief=stance,direct_observation=False)
  c.execute('insert into integration_map_reports values(?,?,?,?,?)',(key,mid,sender,recipient,json.dumps(result,sort_keys=True)));out.append(result)
 return out
if len(sys.argv)>1:
 with sqlite3.connect(f) as c:
  c.row_factory=sqlite3.Row;before=digest(c);assert len(apply(c))==2;assert digest(c)==before;print('fresh process duplicate unchanged')
 sys.exit()
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_interior_maps/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row;c.execute('pragma foreign_keys=on');c.execute('create table integration_map_reports(id text primary key,map_id text references integration_interior_maps(id),sender integer references actors(id),recipient integer references actors(id),payload text)');c.commit();before=digest(c);c.execute('begin immediate');trial=apply(c);c.rollback();assert digest(c)==before;print('rollback exact');c.execute('begin immediate');result=apply(c);c.commit();assert len(result)==2;after=digest(c);assert apply(c)==result and digest(c)==after;assert not apply(c,645,140);assert c.execute('select count(*) from integration_object_knowledge where actor_id=645').fetchone()[0]==0;assert not c.execute('pragma foreign_key_check').fetchall();assert c.execute('pragma integrity_check').fetchone()[0]=='ok';print(json.dumps(result,indent=2));print('duplicate, knowledge isolation, integrity passed')
subprocess.run([sys.executable,__file__,'verify'],check=True)
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
