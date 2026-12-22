import sqlite3,json,hashlib,subprocess,sys
from pathlib import Path
p=Path(__file__).parent; f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(p.parent/'unified_307_action/recovered.db') as a,sqlite3.connect(f) as b:a.backup(b)
sha=lambda b:hashlib.sha256(b.encode()).hexdigest()
def worker(x):return json.loads(subprocess.check_output([sys.executable,str(p/'worker.py')],input=json.dumps(x),text=True))
with sqlite3.connect(f) as c:
 c.execute('begin immediate');tick,day=c.execute('select tick,day from integration_clock').fetchone();_,old,b,h=c.execute('select * from integration_aeon').fetchone();assert sha(b)==h
 x=worker(dict(snapshot=json.loads(b),tick=tick));assert not x['results'] and x['snapshot']==json.loads(b)
 c.execute('create table integration_aeon_rng(id integer primary key references integration_aeon(id), state text not null, sha256 text not null)');v=json.dumps(x['rng']);c.execute('insert into integration_aeon_rng values(1,?,?)',(v,sha(v)));c.execute('update integration_aeon set tick=?',(tick,));c.commit()
with sqlite3.connect(f) as c:
 tick,day=c.execute('select tick,day from integration_clock').fetchone();b,h=c.execute('select snapshot,sha256 from integration_aeon').fetchone();v,rh=c.execute('select state,sha256 from integration_aeon_rng').fetchone();assert sha(b)==h and sha(v)==rh
 x=dict(snapshot=json.loads(b),rng=json.loads(v));deadline=int(x['snapshot']['missions']['1']['ends_tick']/1800)
 early=worker(dict(x,tick=deadline-1));assert not early['results'] and early['rng']==x['rng'];a=worker(dict(x,tick=deadline));b=worker(dict(x,tick=deadline));assert a==b and len(a['results'])==1
 repeat=worker(dict(snapshot=a['snapshot'],rng=a['rng'],tick=deadline));assert not repeat['results'] and repeat['rng']==a['rng'];assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 result=dict(day=day,tick=tick,deadline=deadline,early_rejected=True,deterministic_future_probe=True,duplicate_resolution_prevented=True,probe_result=a['results'],probe_mission=a['snapshot']['missions']['1'],actual_mission_active=x['snapshot']['missions']['1']['is_active']);print(json.dumps(result,indent=2));(p/'results.json').write_text(json.dumps(result,indent=2))
