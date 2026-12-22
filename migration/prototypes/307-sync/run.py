import sqlite3,json,hashlib,subprocess,sys
from pathlib import Path
p=Path(__file__).parent;r=p.parent
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_aeon_rng/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
with sqlite3.connect(f) as c:
 c.execute('begin immediate');tick,day=c.execute('select tick,day from integration_clock').fetchone();b,h=c.execute('select snapshot,sha256 from integration_aeon').fetchone();v,rh=c.execute('select state,sha256 from integration_aeon_rng').fetchone();assert sha(b)==h and sha(v)==rh
 x=json.loads(subprocess.check_output([sys.executable,str(r/'unified_aeon_rng/worker.py')],input=json.dumps(dict(snapshot=json.loads(b),rng=json.loads(v),tick=tick)),text=True));assert not x['results'];assert x['rng']==json.loads(v);assert x['snapshot']==json.loads(b)
 # enforce timestamp equality for future mission snapshot writes
 c.execute('create trigger if not exists aeon_tick_guard before update on integration_aeon when NEW.tick != (select tick from integration_clock) begin select raise(abort,\'Aeon clock mismatch\'); end');c.execute('update integration_aeon set tick=?',(tick,));
 try:c.execute('update integration_aeon set tick=?',(tick+1,));raise AssertionError('guard failed')
 except sqlite3.IntegrityError:pass
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit()
 result=dict(day=day,tick=tick,mission_active=x['snapshot']['missions']['1']['is_active'],rng_unchanged=True,invalid_tick_rejected=True);print(json.dumps(result));(p/'results.json').write_text(json.dumps(result,indent=2))
