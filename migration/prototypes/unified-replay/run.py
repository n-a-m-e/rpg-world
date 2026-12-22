import sys,os,json,sqlite3,hashlib,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
from engine import db,simulation,health,agriculture
from maxim.decisions.nac import NAc,Valence
from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
from popsim.people import new_person,goal

def cycle(dest,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  seller,buyer,_=s['trade_fixture'];stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
  cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
  person=new_person('142');person['condition'].update(s.get('goal_execution',s['meal'])['condition']);person['condition']['health']=round(health.build_health_packet(c,142)['functional_capacity'])
  if person['condition']['nourishment']>=70:return False
  vals={'cash':cash(buyer),'food':stock(buyer),'raw':0,'position':'bakery','shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False}
  v=PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
  plan=BoundedPlanner().choose(v)['selected']['steps'];assert plan[0]['recipe']=='prepare',plan
  state,err=expand(v,initial(v),plan[0],3);assert state is not None,err
  c.execute('insert into integration_receipts values(?,?,?)',('goal:301:142:2',d,'prepare'));agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']
  if crash:os._exit(73)
  person['condition'].update({k:state[k] for k in person['condition'] if k in state})
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'memory.json';f.write_bytes(blob);t=json.loads(blob)["saved_at"]+1
   with patch("maxim.decisions.nac.time.time",return_value=t),patch("maxim.decisions.nac.time.time_ns",return_value=int(t*1e9)):
    n=NAc();n.load(str(f),apply_decay=False);learn=n.observe(event_type='social',event_signature='meal:142',outcome_type='result',outcome_signature='prepared',outcome_valence=Valence.POSITIVE,delta_seconds=1.).predicted_value;n.save(str(f),overwrite=True)
   blob=f.read_bytes()
  result=dict(day=d,condition=person['condition'],stock=stock(buyer),supplier_stock=stock(seller),cash=[cash(seller),cash(buyer)],learning=learn,goal_satisfied=person['condition']['nourishment']>=70,elapsed_local_ticks=2)
  s['goal_execution']=result;c.execute('update integration_checkpoint set payload=?,memory=?,sha256=? where id=1',(json.dumps(s),blob,hashlib.sha256(blob).hexdigest()));c.commit();return True

def inspect(dest):
 with sqlite3.connect(dest) as c:
  d,raw,b,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert hashlib.sha256(b).hexdigest()==h;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();s=json.loads(raw);seller,buyer,_=s['trade_fixture'];return dict(day=d,result=s.get('goal_execution'),stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall(),receipts=c.execute('select * from integration_receipts order by 1').fetchall(),memory_hash=h)
if len(sys.argv)>1:cycle(Path(sys.argv[1]),len(sys.argv)>2);sys.exit(0)
out={}
for mode in ['continuous','recovered']:
 dest=p/(mode+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_meal/world.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 before=inspect(dest)
 if mode=='recovered':
  x=subprocess.run([sys.executable,__file__,str(dest),'crash']);assert x.returncode==73;assert inspect(dest)==before
  subprocess.run([sys.executable,__file__,str(dest)],check=True)
 else:assert cycle(dest)
 after=inspect(dest);assert after['result']['goal_satisfied'];assert not cycle(dest);assert inspect(dest)==after;out[mode]=after
# Maxim serialisation can contain timestamps; compare semantic result and world records separately.
for k in ['day','result','stock','receipts','memory_hash']:assert out['continuous'][k]==out['recovered'][k],k
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
