import sqlite3,json,hashlib,sys
from pathlib import Path
p=Path(__file__).parent
src=p.parent/'unified_feedback_replay/a.db'; dst=p/'world.db'
sha=lambda b:hashlib.sha256(b).hexdigest()
with sqlite3.connect(src) as s,sqlite3.connect(dst) as c:s.backup(c)
with sqlite3.connect(dst) as c:
 c.execute('pragma foreign_keys=on');c.execute('begin immediate')
 day,raw=c.execute('select day,payload from integration_checkpoint').fetchone(); payload=json.loads(raw)
 groups={'autonomous':['planner','meal','goal_execution','feed','continuation_test'],'investigation':['memory','inferred','trace','identity_review'],'exploration':['exploration','exit'],'economic':['purchase','settlement','contract_fixture_test','contract_clock_test','quest_save_hex'],'political':['social','politics'],'discovery':['discovery']}
 c.execute('create table if not exists integration_projection_registry(chain text,key text primary key,classification text not null,source_day integer,sha256 text not null)')
 for chain,keys in groups.items():
  for k in keys:
   v=payload[k]; d=v.get('day',v.get('end')) if isinstance(v,dict) else None
   c.execute('insert into integration_projection_registry values(?,?,?,?,?)',(chain,k,'historical',d,sha(json.dumps(v,sort_keys=True).encode())))
 actors={str(i):loc for i,loc in c.execute('select id,current_location_id from actors where id in (142,645)')}
 balances={str(i):{'cash':cash,'owner':owner,'location':loc,'food':c.execute('select sum(quantity) from commercial_stock where enterprise_id=? and good_id=2',(i,)).fetchone()[0]} for i,cash,owner,loc in c.execute('select id,cash,owner_actor_id,location_id from civilian_enterprises where id in (113,114)')}
 assert actors=={'142':5,'645':5};assert balances['113']['food']==9
 payload['current_projection']={'day':day,'actors':actors,'balances':balances,'historical_registry':'integration_projection_registry','status':'authoritative facts only; specialist plans require revalidation'}
 c.execute('update integration_checkpoint set payload=?',(json.dumps(payload,sort_keys=True),));c.commit()
with sqlite3.connect(dst) as c:
 d,raw=c.execute('select day,payload from integration_checkpoint').fetchone();v=json.loads(raw)
 for k,h in c.execute('select key,sha256 from integration_projection_registry'):assert sha(json.dumps(v[k],sort_keys=True).encode())==h
 assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
 result={'day':d,'historical_records':c.execute('select count(*) from integration_projection_registry').fetchone()[0],'chains':c.execute('select chain,count(*) from integration_projection_registry group by chain').fetchall(),'current':v['current_projection'],'integrity':'ok','foreign_keys':0}
 print(json.dumps(result,indent=2));(p/'results.json').write_text(json.dumps(result,indent=2))
