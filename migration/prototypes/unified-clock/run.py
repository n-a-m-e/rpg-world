import sys,sqlite3,json,hashlib,tempfile,os,subprocess
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]
from engine import db,simulation,health
from maxim.decisions.nac import NAc,Valence

def run(dest):
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,b,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert d==simulation.current_day(c);assert hashlib.sha256(b).hexdigest()==h;s=json.loads(raw)
  # Anchor logical time to existing saved timestamp, then advance one campaign day.
  epoch=json.loads(b)['saved_at'];t=epoch+86400
  simulation.advance_connection(c,1);assert simulation.current_day(c)==d+1
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'memory.json';f.write_bytes(b)
   with patch('maxim.decisions.nac.time.time',return_value=t),patch('maxim.decisions.nac.time.time_ns',return_value=int(t*1e9)):
    n=NAc();n.load(str(f),apply_decay=False);n.save(str(f),overwrite=True)
   b=f.read_bytes()
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  seller,buyer,_=s['trade_fixture']; balances=c.execute('select id,cash from civilian_enterprises where id in (?,?) order by id',(seller,buyer)).fetchall();stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall()
  projection=dict(day=d+1,locations=[loc(142),loc(645)],balances=[list(x) for x in balances],stock=[list(x) for x in stock],health=health.build_health_packet(c,142)['functional_capacity'],memory_time=t,observation_day=s['memory']['645']['seen_day'],plan_status='invalidated pending replan',condition_status='historical pending physiological update',quest_status='historical independent economy')
  s['current_projection']=projection;s['day']=d+1;c.execute('update integration_checkpoint set day=?,payload=?,memory=?,sha256=? where id=1',(d+1,json.dumps(s),b,hashlib.sha256(b).hexdigest()));c.commit()
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
  return dict(projection=projection,memory_hash=hashlib.sha256(b).hexdigest())
if len(sys.argv)>1: print(json.dumps(run(Path(sys.argv[1]))));sys.exit()
out={}
for mode in ['continuous','restart']:
 dest=p/(mode+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_goal/continuous.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 out[mode]=run(dest) if mode=='continuous' else json.loads(subprocess.check_output([sys.executable,__file__,str(dest)],text=True).splitlines()[-1])
assert out['continuous']==out['restart'],out
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
