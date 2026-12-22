import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;sys.path[:0]=['/mnt/data/newtests/Caerness-master','/tmp/benchnew/The-Playing-God-main/src'];from engine import db,simulation,religion
from playing_god.core.world import World
out=[]
for name,strength,fulfill in [('observed',1.,True),('neglected',1.,False),('missed',.1,False)]:
 dest=p/('rite_'+name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p.parent/'chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 w=World(seed=1947,population=2);t=w.agents[0];t.traits['discipline']=1.;t.traits['risk_tolerance']=1.;t.stress=0.;w.create_intervention(kind='dream',target_id=t.id,theme='household remembrance',suggested_action='train',strength=strength);w.day=1;dream=w.resolve_interventions()[0]
 with db.connect() as c:
  day=simulation.current_day(c);r={'name':name,'noticed':dream.noticed};oid=None;obs=None
  if dream.noticed:
   religion.set_affiliation(c,99,'hearth_rites',practice_intensity=60)
   oid=religion.add_obligation(c,'Remember ancestors',obligation_kind='ritual',due_day=day+5,actor_id=99,tradition='hearth_rites',reputation_stakes=20)
   obs=religion.add_observance(c,'hearth_rites','Household remembrance',due_day=day+5,recurrence_days=7,location_id=15)
  simulation.advance_connection(c,5)
  if fulfill and oid:religion.fulfill_obligation(c,oid)
  simulation.advance_connection(c,25)
  r['obligation']=dict(c.execute('select status,fulfilled_day from religious_obligations where id=?',(oid,)).fetchone()) if oid else None
  r['observance_days']=[x[0] for x in c.execute('select day from religious_observance_instances where observance_id=? order by day',(obs,))] if obs else []
  rep=c.execute("select value from social_reputation where subject_kind='actor' and subject_id=99 and domain='religious_reliability'").fetchone();r['reputation']=rep[0] if rep else None;r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall());out.append(r);print(r)
(p/'religion_results.json').write_text(json.dumps(out,indent=2))
