import sys,os,json,sqlite3,subprocess,hashlib,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent;sys.path[:0]=[str(r/'retest/src/Caerness-master'),str(r/'interdependence/loom-engine-main/python')]
from engine import db,simulation,belief
from loom_engine.ruleset_ast import evaluate_action,make_context
# Actual existing allegation, not proof of culpability.
report=json.loads(subprocess.check_output([sys.executable,str(r/'injury_mystery/physical.py')],env={**os.environ,'PYTHONPATH':glob.glob(str(r/'injury_mystery/src/bak*'))[0]}))
out=[]
for depth in [1,4]:
 dest=p/f'{depth}.db';dest.unlink(missing_ok=True)
 with sqlite3.connect(r/'unified_social/4.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 with db.connect() as c:
  c.execute('begin immediate');d,raw,blob,h=c.execute('select day,payload,memory,sha256 from integration_checkpoint').fetchone();s=json.loads(raw);assert d==simulation.current_day(c);assert hashlib.sha256(blob).hexdigest()==h
  loc=lambda a:c.execute('select current_location_id from actors where id=?',(a,)).fetchone()[0]
  assert loc(142)==loc(645)==s['location']; account=report['reports'][depth-1];confidence=account['identity_confidence'];state={'epoch':0,'worldSeed':0,'entities':{'142':{'properties':{},'tags':[]}}};check={'type':'check','roll':{'type':'dice','equation':'1d20+8'},'dc':{'type':'literal','value':15},'degrees':{'success':{'condition':{'type':'delta_gte','value':0},'mutations':[]}}};v=evaluate_action(state,check,make_context(state,'142',5));accepted=None
  if confidence>0 and v['degree']=='success':
   cid=belief.ensure_claim(c,'injury:645:140:responsibility','Teren caused Sable’s injury');e=belief.add_claim_evidence(c,cid,evidence_kind='testimony',summary='Transmitted witness allegation; identity confidence only',reliability=confidence,source_actor_id=99);accepted=belief.observe_claim(c,142,cid,e).as_dict()
  result=dict(day=d,depth=depth,confidence=confidence,check=v['degree'],roll=v['roll'],belief=accepted,location=loc(142),cause_proven=False);eid=simulation.log_event(c,simulation.SimEvent(d,'identity_review','Identity review',json.dumps(result),source_actor_id=142,visibility='private'));result['event']=eid;s['identity_review']=result;c.execute('insert into integration_receipts values(?,?,?)',(f'identity_review:{d}',d,'identity_review'));c.execute('update integration_checkpoint set payload=? where id=1',(json.dumps(s),));c.commit()
 with db.connect() as c:
  assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();s2=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s2==s;assert c.execute('select sha256 from integration_checkpoint').fetchone()[0]==h;result['reload']=True
 out.append(result)
(p/'results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
