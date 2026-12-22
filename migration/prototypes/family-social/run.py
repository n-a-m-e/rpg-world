import sys,sqlite3,json,hashlib,glob,subprocess,tempfile
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'retest/src/Maxim-main/src'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
from engine import simulation,relationships
from onesim.tom import note_perception
from maxim.decisions.nac import NAc,Valence
sha=lambda b:hashlib.sha256(b).hexdigest()
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_family/recovered.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row;c.execute('begin immediate');d,t=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);a=645;b=140;loc=c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0];assert loc==c.execute('select current_location_id from actors where id=?',(b,)).fetchone()[0];assert s['family_action']['tick_after']==t
 name=c.execute('select name from locations where id=?',(loc,)).fetchone()[0];perceptions={}
 for x,y in [(a,b),(b,a)]:
  mem={};note_perception(mem,str(y),c.execute('select name from actors where id=?',(y,)).fetchone()[0],str(loc),name,'unknown','co-location proxy',d,d);perceptions[str(x)]=mem
 # Family activity is already completed; record its outcome without inventing reciprocal consent.
 old,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(a,)).fetchone();assert sha(old)==h
 with tempfile.TemporaryDirectory() as tmp:
  m=Path(tmp)/'memory.json';m.write_bytes(old);n=NAc();n.load(str(m),apply_decay=False);clock=json.loads(old)['saved_at']+10800
  with patch('time.time',return_value=clock):
   v=n.observe(event_type='social',event_signature='family:140',outcome_type='result',outcome_signature='duty_completed',outcome_valence=Valence.POSITIVE,delta_seconds=10800).predicted_value;n.get_links_for_event('family:140')[0].last_observed=clock;n.save(str(m),overwrite=True)
  blob=m.read_bytes();c.execute('update integration_actor_memory set memory=?,sha256=? where actor_id=?',(blob,sha(blob),a))
 result=dict(day=d,tick=t,perceptions=perceptions,expectation=v,actor=a,spouse=b,location=loc);s['family_social_feedback']=result;c.execute('update integration_checkpoint set payload=?',(json.dumps(s),));c.execute('insert into integration_receipts values(?,?,?)',('family_feedback:15042',d,'family_feedback'));assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));c.commit()
with sqlite3.connect(f) as c:assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
print(json.dumps(result,indent=2));(p/'results.json').write_text(json.dumps(result,indent=2))
