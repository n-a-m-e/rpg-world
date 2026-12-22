import sys,os,json,sqlite3
from pathlib import Path
p=Path(__file__).parent; root=p.parent
sys.path[:0]=[str(root/'newtests/Caerness-master'),str(next(Path('/tmp/rpgtest').glob('bakerrrr-*')))]
from engine import db,law,civilian,simulation
import subprocess
def assess(owner,context):
 return json.loads(subprocess.check_output([sys.executable,str(p/"physical.py"),json.dumps([owner,context])],env={**os.environ,"PYTHONPATH":str(next(Path("/tmp/rpgtest").glob("bakerrrr-*")))},text=True))
from engine import db,law,civilian,simulation
out=[]
for name,owner,context in [('private',99,'actor_drop'),('salvage',None,'scene_salvage'),('own',140,'actor_drop')]:
 dest=p/(name+'.db');dest.unlink(missing_ok=True)
 with sqlite3.connect(root/'chain_next/success.db') as a,sqlite3.connect(dest) as b:a.backup(b)
 os.environ['CAERNESS_DB_PATH']=str(dest)
 claim=assess(owner,context)
 with db.connect() as c:
  a=civilian.create_enterprise(c,'Claimant fixture','merchant_house',location_id=15,cash=100,owner_actor_id=99)
  b=civilian.create_enterprise(c,'Respondent fixture','merchant_house',location_id=15,cash=100,owner_actor_id=140)
  j=law.create_jurisdiction(c,'test-provenance','Test jurisdiction','local',location_id=15,priority=100)
  law.add_rule(c,j,'test-property','Property claim','property',evidence_threshold=50,default_remedy='restitution')
  law.create_office(c,'test-office','Test office',j,location_id=15,capacity=100,integrity=70,corruption_pressure=0)
  case=law.file_case(c,location_id=15,matter_kind='property',claim_text='Disputed item fixture',claimant_enterprise_id=a,respondent_enterprise_id=b,amount_claimed=20)
  # Provisional evidence mapping; entitlement is not proof of actual theft.
  law.add_case_evidence(c,case,'provenance','Item entitlement assessment',strength=100 if claim['latent_claim_violation'] else 25,metadata=claim)
  simulation.advance_connection(c,40)
  out.append(dict(branch=name,claim=claim,case=dict(c.execute('select * from law_cases where id=?',(case,)).fetchone()),judgment=dict(c.execute('select * from law_judgments where case_id=?',(case,)).fetchone()),cash=[c.execute('select cash from civilian_enterprises where id=?',(i,)).fetchone()[0] for i in (a,b)],integrity=c.execute('pragma integrity_check').fetchone()[0],fk=len(c.execute('pragma foreign_key_check').fetchall())))
(p/'results.json').write_text(json.dumps(out,indent=2))
