import sqlite3,json,hashlib,sys,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,str(r/'retest/src/Maxim-main/src'))
from maxim.decisions.nac import NAc,Valence
sha=lambda b:hashlib.sha256(b).hexdigest()
def learn(c,receipt):
 row=c.execute('select * from integration_receipts where event_key=?',(receipt,)).fetchone()
 if not row or row[2]!='purchase':raise ValueError('unsupported or uncommitted outcome')
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);x=s['scarcity_purchase'];print('source',x)
 if receipt!=f"scarcity-purchase:{x['tick']-1}":raise ValueError('unmapped receipt')
 if c.execute('select 1 from integration_learning where receipt=?',(receipt,)).fetchone():return False
 actor=c.execute('select owner_actor_id from civilian_enterprises where id=113').fetchone()[0];old,h=c.execute('select memory,sha256 from integration_actor_memory where actor_id=?',(actor,)).fetchone();assert sha(old)==h
 with tempfile.TemporaryDirectory() as tmp:
  m=Path(tmp)/'memory.json';m.write_bytes(old);n=NAc();n.load(str(m),apply_decay=False);clock=json.loads(old)['saved_at'];key='procurement:food'
  with patch('time.time',return_value=clock):
   v=n.observe(event_type='tool',event_signature=key,outcome_type='result',outcome_signature='purchase_completed',outcome_valence=Valence.POSITIVE,delta_seconds=0.).predicted_value;n.get_links_for_event(key)[0].last_observed=clock;n.save(str(m),overwrite=True)
  blob=m.read_bytes()
 c.execute('update integration_actor_memory set memory=?,sha256=? where actor_id=?',(blob,sha(blob),actor));c.execute('insert into integration_learning values(?,?,?,?,?)',(receipt,actor,x['tick'],v,sha(blob)));return True
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_loom_service/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('create table integration_learning(receipt text primary key references integration_receipts(event_key),actor integer references actors(id),source_tick integer,expectation real,memory_hash text)');c.commit();c.execute('begin immediate');assert learn(c,'scarcity-purchase:15034');c.rollback();assert not c.execute('select * from integration_learning').fetchall();c.execute('begin immediate');assert learn(c,'scarcity-purchase:15034');c.commit();before=sha('\n'.join(c.iterdump()).encode());assert not learn(c,'scarcity-purchase:15034');assert before==sha('\n'.join(c.iterdump()).encode());print('learning',c.execute('select * from integration_learning').fetchall());assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
subprocess.run([sys.executable,str(r/'unified_purchase_close/restore.py'),str(f)],check=True)
