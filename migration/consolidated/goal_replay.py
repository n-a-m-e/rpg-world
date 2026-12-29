import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from rpg_world.characters import learn_checkpoint_memory
from rpg_world.runtime import selected_plan_step
from rpg_world.state import record_integration_receipt, persist_checkpoint_payload, backup, sha, verify_checkpoint
import sys,os,json,sqlite3,hashlib,tempfile,subprocess
from pathlib import Path
import argparse
parser=argparse.ArgumentParser(description="Goal execution and rollback regression")
parser.add_argument("--source-root",type=Path,required=True)
parser.add_argument("--output",type=Path,required=True)
parser.add_argument("--fixture",type=Path,required=True)
parser.add_argument("--profile",choices=["deterministic","historical"],default="deterministic")
parser.add_argument("--child",type=Path)
parser.add_argument("--crash",action="store_true")
a=parser.parse_args()
r=a.source_root.resolve(strict=True)
p=a.output.resolve()
fixture=a.fixture.resolve(strict=True)
profile=a.profile
child_args=["--source-root",str(r),"--output",str(p),"--fixture",str(fixture),"--profile",profile]
if a.child is None:p.mkdir(parents=True,exist_ok=False)

sys.path[:0]=[str(r/'retest/src'/x) for x in ['Caerness-master','Maxim-main/src']]+[str(r/'replan/popsim-main/src')]
from engine import db,simulation,health,agriculture
from maxim.decisions.nac import NAc,Valence
from popsim.planning import BoundedPlanner,PerceivedState,expand,initial
from popsim.people import new_person,goal

def cycle(dest,crash=False):
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,s,blob=verify_checkpoint(c,simulation.current_day(c))
  seller,buyer,_=s['trade_fixture'];stock=lambda x:c.execute('select coalesce(sum(quantity),0) from commercial_stock where enterprise_id=? and good_id=2',(x,)).fetchone()[0]
  cash=lambda x:c.execute('select cash from civilian_enterprises where id=?',(x,)).fetchone()[0]
  person=new_person('142');person['condition'].update(s.get('goal_execution',s['meal'])['condition']);person['condition']['health']=round(health.build_health_packet(c,142)['functional_capacity'])
  if person['condition']['nourishment']>=70:return False
  vals={'cash':cash(buyer),'food':stock(buyer),'raw':0,'position':'bakery','shop_stock':stock(seller),'household_food':0,'social_partners':[],'worker':False}
  v=PerceivedState('142',d,person['condition'],{k:{'value':v,'tick':d,'source':'Caerness projection','confidence':1} for k,v in vals.items()},[goal('142','nourishment','pressure',30,70)],person['preferences'],person['competencies']['recipes'],3,person['routine'],{'due':32,'fulfilled':True})
  state=selected_plan_step(BoundedPlanner(),v,initial,expand,expected_recipe='prepare',budget=3)
  record_integration_receipt(c,'goal:301:142:2',d,'prepare');agriculture._stock_upsert(c,buyer,5,2,-1,d);assert stock(buyer)==state['food']
  if crash:os._exit(73)
  person['condition'].update({k:state[k] for k in person['condition'] if k in state})
  t=json.loads(blob)["saved_at"]+1 if profile=="deterministic" else None
  learn,blob=learn_checkpoint_memory(NAc,blob,clock=t,signature='meal:142',outcome='prepared',valence=Valence.POSITIVE)
  result=dict(day=d,condition=person['condition'],stock=stock(buyer),supplier_stock=stock(seller),cash=[cash(seller),cash(buyer)],learning=learn,goal_satisfied=person['condition']['nourishment']>=70,elapsed_local_ticks=2)
  s['goal_execution']=result;persist_checkpoint_payload(c,s,memory=blob,checkpoint_id=1);c.commit();return True

def inspect(dest):
 with sqlite3.connect(dest) as c:
  d,raw,b,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();assert sha(b)==h;assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();s=json.loads(raw);seller,buyer,_=s['trade_fixture'];return dict(day=d,result=s.get('goal_execution'),stock=c.execute('select enterprise_id,quantity from commercial_stock where enterprise_id in (?,?) and good_id=2 order by enterprise_id',(seller,buyer)).fetchall(),receipts=c.execute('select * from integration_receipts order by 1').fetchall(),memory_hash=h)
if a.child is not None:cycle(a.child,a.crash);sys.exit(0)
out={}
for mode in ['continuous','recovered']:
 dest=p/(mode+'.db');dest.unlink(missing_ok=True)
 backup(fixture, dest)
 before=inspect(dest)
 if mode=='recovered':
  x=subprocess.run([sys.executable,__file__,*child_args,"--child",str(dest),"--crash"]);assert x.returncode==73;assert inspect(dest)==before
  subprocess.run([sys.executable,__file__,*child_args,"--child",str(dest)],check=True)
 else:assert cycle(dest)
 after=inspect(dest);assert after['result']['goal_satisfied'];assert not cycle(dest);assert inspect(dest)==after;out[mode]=after
# Maxim serialisation can contain timestamps; compare semantic result and world records separately.
for k in ['day','result','stock','receipts']+(['memory_hash'] if profile=='deterministic' else []):assert out['continuous'][k]==out['recovered'][k],k
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
