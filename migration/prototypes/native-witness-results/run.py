import sys,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent
sys.path.insert(0,glob.glob(str(r/'injury_mystery/src/bak*'))[0])
from game.identity_evidence import build_witness_subject_account,transmitted_subject_account
from game.components import CreatureIdentity,NPCMemory
sha=lambda b:hashlib.sha256(b).hexdigest()
f=p/'world.db'
with sqlite3.connect(r/'unified_306_gate/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();raw=c.execute('select payload from integration_checkpoint').fetchone()[0];s=json.loads(raw)
 actors={i:N(personal_name=n,common_name='human',creature_type='human') for i,n,l in c.execute('select id,name,current_location_id from actors where id in (142,645)')};loc=dict(c.execute('select id,current_location_id from actors where id in (142,645)'));assert loc[142]==loc[645]
 # No authoritative tile coordinates or lighting: do not invent them. Native fallback quality, no recognition credentials.
 sim=N(ecs={CreatureIdentity:actors},tick=tick,seed=1947);sim.ecs=N(get=lambda k: {CreatureIdentity:actors}.get(k,{}))
 account=build_witness_subject_account(sim,142,645);report=transmitted_subject_account(account,channel='rumor',source_eid=142,confidence=1.,propagation_depth=1)
 assert account['suspect_eid'] is None and account['identity_confidence']==0
 result={'day':day,'tick':tick,'observer':142,'location':loc[142],'account':account,'transmission':report,'identity_claim_permitted':False,'missing':['tile coordinates','lighting','verified recognition history']}
 s['current_projection']['native_witness']=result
 c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.execute('insert into integration_receipts values(?,?,?)',('native-witness:306:142:14689',day,'witness'));c.commit()
with sqlite3.connect(f) as c:
 s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);assert s['current_projection']['native_witness']['identity_claim_permitted']==False
 assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall()
result['restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_306_recovery/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
