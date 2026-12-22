import sqlite3,json,hashlib,subprocess,sys,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0])
from onesim.tom import stale_belief
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_cross_entry/recovered.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('begin immediate');d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();s=json.loads(raw);v=s['current_projection'];m=v['investigation'];loc=dict(c.execute('select id,current_location_id from actors'));assert loc[142]!=loc[645];old=json.dumps(m,sort_keys=True);v['investigation_status']='not currently co-located; last known location retained';v['perception_gate']={'day':d,'observer':142,'subject':645,'direct_observation_allowed':False,'reason':'different authoritative locations'};assert json.dumps(m,sort_keys=True)==old;c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.commit()
with sqlite3.connect(f) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
result={'gate':s['current_projection']['perception_gate'],'retained_memory':m,'economic_restore':json.loads(subprocess.check_output([sys.executable,str(r/'unified_feedback_replay/restore.py'),str(f)]))};(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
