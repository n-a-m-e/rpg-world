import sqlite3,sys,json,hashlib,subprocess
from pathlib import Path
from dataclasses import asdict
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,str(r/'replan/popsim-main/src'))
from popsim.resources import Economy
from popsim.primitives import operate,available,DomainConflict
f=p/'world.db'
def digest(c):return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
if len(sys.argv)==1:
 with sqlite3.connect(r/'unified_reserve/continuous.db') as a,sqlite3.connect(f) as b:a.backup(b)
 with sqlite3.connect(f) as c:
  day=c.execute('select day from integration_checkpoint').fetchone()[0];actor=645;loc=str(c.execute('select current_location_id from actors where id=?',(actor,)).fetchone()[0]);qty=c.execute('select sum(quantity) from commercial_stock where enterprise_id=113 and good_id=2').fetchone()[0];assert qty==12
  e=Economy();e.positions[str(actor)]={'node':loc};e.holdings['food:113']={'id':'food:113','owner':str(actor),'quantity':qty,'resource':'food','location':loc,'carrier':None};tick=day*48
  for kind,target,n in [('time',str(actor),1),('stock','food:113',2)]:operate(e,str(actor),'test-next-reservation',tick,{'kind':'reserve','version':1,'terms':{'kind':kind,'target':target,'quantity':n,'start':tick,'end':tick+1}})
  blob=json.dumps(asdict(e),sort_keys=True);c.execute('create table if not exists integration_popsim(day integer primary key,snapshot text,sha256 text)');c.execute('insert into integration_popsim values(?,?,?)',(day,blob,hashlib.sha256(blob.encode()).hexdigest()));c.commit();before=digest(c)
 subprocess.run([sys.executable,__file__,'restore'],check=True)
 with sqlite3.connect(f) as c:assert digest(c)==before;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
else:
 with sqlite3.connect(f) as c:
  day,blob,h=c.execute('select * from integration_popsim').fetchone();assert hashlib.sha256(blob.encode()).hexdigest()==h;e=Economy(**json.loads(blob));assert day==c.execute('select day from integration_checkpoint').fetchone()[0];assert e.holdings['food:113']['quantity']==c.execute('select sum(quantity) from commercial_stock where enterprise_id=113 and good_id=2').fetchone()[0];assert available(e,'food:113')==10;old=asdict(e);fail=[]
  for kind,target,n in [('time','645',1),('stock','food:113',11)]:
   try:operate(e,'645','competitor',day*48,{'kind':'reserve','version':1,'terms':{'kind':kind,'target':target,'quantity':n,'start':day*48,'end':day*48+1}});raise AssertionError('accepted')
   except DomainConflict as ex:fail.append(str(ex));assert asdict(e)==old
  result={'day':day,'stock':12,'reserved':2,'available':10,'conflicts':fail,'snapshot_bytes':len(blob),'fixture_reservation':True};print(json.dumps(result));(p/'results.json').write_text(json.dumps(result,indent=2))
