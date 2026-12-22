import os,sys,json,sqlite3,subprocess,glob
from pathlib import Path
p=Path(__file__).parent
physical=json.loads(subprocess.check_output([sys.executable,str(p/'physical.py')],env={**os.environ,'PYTHONPATH':glob.glob('/tmp/rpgtest/bakerrrr-*')[0]}))
sys.path.insert(0,'/mnt/data/newtests/Caerness-master')
from engine import db,belief
out={}; dest=p/'witness.db';dest.unlink(missing_ok=True)
with sqlite3.connect('/mnt/data/chain_next/success.db') as a,sqlite3.connect(dest) as z:a.backup(z)
os.environ['CAERNESS_DB_PATH']=str(dest)
with db.connect() as c:
 cid=belief.ensure_claim(c,'test:witness:identity','The observed person was actor 140')
 def grant(actor,account,polarity='supports'):
  r=account.get('identity_confidence',0)
  assert r>0
  e=belief.add_claim_evidence(c,cid,evidence_kind='witness_report',summary='Reported identity allegation',polarity=polarity,reliability=r,metadata=account)
  belief.observe_claim(c,actor,cid,e)
 grant(99,physical['original'])
 for actor,report in zip([143,144,145,146],physical['reports']):
  if report['suspect_eid'] is not None:grant(actor,report)
 grant(147,physical['original']);grant(147,physical['conflicting'],'contradicts')
 for actor in [99,143,144,145,146,147]:out[str(actor)]=[x for x in belief.actor_belief_envelope(c,actor,limit=1000) if x['claim_id']==cid]
 integrity=c.execute('pragma integrity_check').fetchone()[0];fk=len(c.execute('pragma foreign_key_check').fetchall())
(p/'results.json').write_text(json.dumps({'physical':physical,'beliefs':out,'integrity':integrity,'fk':fk},indent=2))
print([(a,[(x['stance'],x['confidence']) for x in rows]) for a,rows in out.items()],integrity,fk)
