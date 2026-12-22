import sqlite3,json,sys,subprocess,hashlib,os
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=Path(sys.argv[1]);sha=lambda b:hashlib.sha256(b).hexdigest()
if 'init' in sys.argv:
 f.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_policy_gate/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
def worker(x):return json.loads(subprocess.check_output([sys.executable,str(p/'worker.py')],input=json.dumps(x).encode()))
with sqlite3.connect(f) as c:
 c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];key=f'aeon-investigation:{tick}'
 if c.execute('select 1 from integration_receipts where event_key=?',(key,)).fetchone():print('duplicate no-op');sys.exit(0)
 gate=cp['policy_evidence_gate'];assert gate['native_tally']=='rejected' and not gate['identity_verified'];name=c.execute('select name from actors where id=142').fetchone()[0];snapshot=worker(dict(tick=tick,actor=142,name=name,claim=gate['claim']));assert worker(dict(tick=tick,snapshot=snapshot))==snapshot
 c.execute('create table if not exists integration_aeon(id integer primary key, tick integer, snapshot text, sha256 text)');b=json.dumps(snapshot,sort_keys=True);c.execute('insert into integration_aeon values(1,?,?,?)',(tick,b,sha(b.encode())))
 if 'crash' in sys.argv:os._exit(80)
 cp['aeon_pending']={'claim':gate['claim'],'tick':tick,'actor':142,'status':'pending','sha256':sha(b.encode())};c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.execute('insert into integration_receipts values(?,?,?)',(key,day,'aeon_assignment'));assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit()
print(json.dumps(snapshot,indent=2))
