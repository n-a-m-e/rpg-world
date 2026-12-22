import sqlite3,json,hashlib,sys,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,str(r/'retest/src/Maxim-main/src'))
from maxim.decisions.nac import NAc,Valence
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(c):return sha('\n'.join(c.iterdump()).encode())
def learn(c,key):
 row=c.execute('select day,result from integration_receipts where event_key=?',(key,)).fetchone()
 if not row or row[1]!='exploration':raise ValueError('no exploration receipt')
 x=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0])['access_roundtrip'];assert key==f"access-roundtrip:{x['tick_before']}" and x['tick_after']//48==row[0] and x['path'] and x['return_path']
 if c.execute('select 1 from integration_learning where receipt=?',(key,)).fetchone():return False
 actor=x['actor'];old=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(actor,)).fetchone();n=NAc();clock=x['tick_after']*1800
 with tempfile.TemporaryDirectory() as tmp:
  m=Path(tmp)/'memory.json'
  if old:
   assert sha(old[0])==old[1];m.write_bytes(old[0]);n.load(str(m),apply_decay=False);clock=max(clock,json.loads(old[0])['saved_at'])
  with patch('time.time',return_value=clock):
   k=f"exploration:site:{x['site']}";v=n.observe(event_type='tool',event_signature=k,outcome_type='result',outcome_signature='roundtrip_completed',outcome_valence=Valence.POSITIVE,delta_seconds=0.).predicted_value;n.get_links_for_event(k)[0].last_observed=clock;n.save(str(m),overwrite=True)
  blob=m.read_bytes();z=NAc();z.load(str(m),apply_decay=False);assert z.get_links_for_event(k)[0].predicted_value==v
 c.execute('insert into integration_actor_memory values(?,?,?) on conflict(actor_id) do update set memory=excluded.memory,sha256=excluded.sha256',(actor,blob,sha(blob)));c.execute('insert into integration_learning values(?,?,?,?,?)',(key,actor,x['tick_after'],v,sha(blob)));return True
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_access_move/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('pragma foreign_keys=on');before=digest(c);key='access-roundtrip:15042';c.execute('begin immediate');assert learn(c,key);trial=digest(c);c.rollback();assert digest(c)==before;c.execute('begin immediate');assert learn(c,key);assert digest(c)==trial;c.commit();after=digest(c);assert not learn(c,key);assert digest(c)==after
 try:learn(c,'missing')
 except ValueError:pass
 else:raise AssertionError('accepted missing receipt')
 assert digest(c)==after;print('rollback, deterministic replay, duplicate and missing receipt guards passed');print(c.execute('select * from integration_learning').fetchall());print('clock',c.execute('select * from integration_clock').fetchall());assert not c.execute('pragma foreign_key_check').fetchall()
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
