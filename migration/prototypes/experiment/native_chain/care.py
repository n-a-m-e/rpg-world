import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent;sys.path.insert(0,str(p.parent/'newtests/Caerness-master'))
from engine import db,simulation,health
out=[]
for branch in ['control','rest','clinic']:
 dest=p/(branch+'-care.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(p/'injury.db') as a,sqlite3.connect(dest) as z:a.backup(z)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  day=simulation.current_day(c);cid=c.execute("select id from health_conditions where actor_id=99 and label='Expedition injury'").fetchone()[0];r={'branch':branch,'start':health.build_health_packet(c,99),'timeline':[]}
  if branch=='rest':health.add_treatment(c,99,'rest',condition_id=cid,quality=80,adherence=80,end_day=day+30)
  if branch=='clinic':
   loc=health._care_location(c,99);site=health.create_care_site(c,'test:clinic','Test clinic',location_id=loc,quality=80,capacity_per_day=2,metadata={'aggregate_provider_domains':{'medicine':80}});health.request_care(c,99,cid,site_id=site)
  for offset in [14,30,60]:
   simulation.advance_connection(c,day+offset-simulation.current_day(c));r['timeline'].append({'offset':offset,'health':health.build_health_packet(c,99),'requests':[dict(x) for x in c.execute('select status,treated_day,delay_days from health_care_requests where actor_id=99')],'interactions':[dict(x) for x in c.execute('select id,status,interaction_type,resolution_summary from interactions where proposer_actor_id=99 order by id desc limit 3')]})
  r['integrity']=c.execute('pragma integrity_check').fetchone()[0];r['foreign_keys']=len(c.execute('pragma foreign_key_check').fetchall());out.append(r)
(p/'care.json').write_text(json.dumps(out,indent=2));print([(r['branch'],[(x['offset'],x['health']['functional_capacity'],x['health']['conditions'],x['requests']) for x in r['timeline']]) for r in out])
