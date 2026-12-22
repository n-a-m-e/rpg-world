import os,sys,json,sqlite3,subprocess,glob
from pathlib import Path
p=Path(__file__).parent
sys.path.insert(0,'/mnt/data/newtests/Caerness-master')
from engine import db,simulation
out=p/'access.db';out.unlink(missing_ok=True)
with sqlite3.connect('/mnt/data/physical_audit/spatial.db') as a,sqlite3.connect(out) as b:a.backup(b)
os.environ['CAERNESS_DB_PATH']=str(out)
with db.connect() as c:
 loc,layout=c.execute("select id,notes from locations where name='Test spatial tavern'").fetchone()
 env={**os.environ,'PYTHONPATH':glob.glob('/tmp/rpgtest/bakerrrr-*')[0]}
 def run():return json.loads(subprocess.check_output([sys.executable,str(p/'physical.py')],input=layout.encode(),env=env))
 rows=run(); repeat=rows==run();assert repeat and len(rows)==48
 for r in rows:
  r['event_id']=simulation.log_event(c,simulation.SimEvent(simulation.current_day(c),'property_access_assessment','Property access assessment',json.dumps(r),source_actor_id=r['actor'],location_id=loc,visibility='private'))
 c.commit()
 result={'location':loc,'rows':rows,'repeat':repeat,'integrity':c.execute('pragma integrity_check').fetchone()[0],'fk':len(c.execute('pragma foreign_key_check').fetchall())}
(p/'results.json').write_text(json.dumps(result,indent=2));print({k:v for k,v in result.items() if k!='rows'})
