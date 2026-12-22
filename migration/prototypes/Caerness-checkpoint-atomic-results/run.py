import sqlite3,json,hashlib,os,sys,subprocess,time,resource
from pathlib import Path
p=Path(__file__).parent; dest=p/'world.db'
if len(sys.argv)>1:
 c=sqlite3.connect(dest); c.execute('BEGIN IMMEDIATE'); c.execute('insert into integration_receipts values(?,?,?)',('test:294',294,'validated checkpoint'))
 if sys.argv[1]=='crash1':os._exit(71)
 d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone(); s=json.loads(raw);s['receipt']='test:294';c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),))
 if sys.argv[1]=='crash2':os._exit(72)
 c.commit();os._exit(0)
start=time.monotonic();dest.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'unified/world.db') as a,sqlite3.connect(dest) as b:a.backup(b)
with sqlite3.connect(dest) as c:c.execute('create table integration_receipts(event_key text primary key, day integer not null, result text not null)')
def snapshot():
 with sqlite3.connect(dest) as c:
  d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert hashlib.sha256(blob).hexdigest()==h;assert d==s['day'];assert c.execute('select current_location_id from actors where id=142').fetchone()[0]==s['location'];return dict(day=d,receipt=c.execute('select count(*) from integration_receipts').fetchone()[0],payload_hash=hashlib.sha256(raw.encode()).hexdigest(),memory_hash=h,integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall()))
base=snapshot();out=[]
for mode in ['crash1','crash2','commit','commit']:
 ret=subprocess.run([sys.executable,__file__,mode],capture_output=True);s=snapshot();out.append(dict(mode=mode,exit=ret.returncode,state=s));print(mode,ret.returncode,s)
assert out[0]['state']==out[1]['state']==base
assert out[2]['exit']==0 and out[2]['state']['receipt']==1
assert out[3]['exit']!=0 and out[3]['state']==out[2]['state']
assert all(x['state']['integrity']=='ok' and x['state']['fk']==0 for x in out)
(p/'results.json').write_text(json.dumps(dict(baseline=base,cases=out,seconds=time.monotonic()-start,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),indent=2))
