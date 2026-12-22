import sqlite3,json,sys,subprocess,hashlib
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_followup_inference/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
worker=r/'unified_politics/worker.py'
with sqlite3.connect(f) as c:
 c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];assert not cp['followup_inference']['identity_verified'];ids=[142,645,140];assert c.execute('select count(*) from actors where id in (142,645,140)').fetchone()[0]==3
 # Council decision on whether anonymous evidence warrants an identity-specific sanction.
 votes=['no' if not cp['followup_inference']['identity_verified'] else 'yes','no','yes'];vote=json.loads(subprocess.check_output([sys.executable,str(worker),'vote',*map(str,ids),*votes]));assert vote!='adopted'
 result=dict(day=day,tick=tick,claim=cp['followup_inference']['claim'],identity_verified=False,votes=dict(zip(map(str,ids),votes)),native_tally=vote,sanction_applied=False)
 cp['policy_evidence_gate']=result;c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.execute('insert into integration_receipts values(?,?,?)',(f'policy-evidence:{tick}',day,'policy_evidence_gate'));c.commit()
 assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
result['restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_investigate_action/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
