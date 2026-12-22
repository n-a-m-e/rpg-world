import sys,sqlite3,json,hashlib,glob,subprocess
from pathlib import Path
from types import SimpleNamespace as N
p=Path(__file__).parent;r=p.parent
sys.path[:0]=[glob.glob(str(r/'injury_mystery/src/bak*'))[0],str(r/'retest/src/Aevum-main/src'),glob.glob(str(r/'injury_mystery/src/one-sim*/sim'))[0]]
from game.identity_evidence import build_witness_subject_account
from game.components import CreatureIdentity
from aevum.axiom.resolution import apply_awake_need_drift
from onesim.tom import note_perception
sha=lambda b:hashlib.sha256(b).hexdigest()
f=p/'world.db';f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_investigate_action/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
with sqlite3.connect(f) as c:
 c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);cp=s['current_projection'];attempt=cp['investigation_attempt'];assert attempt['end_tick']==tick
 actor,_,at,b,h=c.execute('select * from integration_aevum').fetchone();assert at==tick and sha(b.encode())==h;ch=json.loads(b);before=dict(ch['needs']);apply_awake_need_drift(ch,(tick-attempt['start_tick'])/2);b=json.dumps(ch,sort_keys=True);c.execute('update integration_aevum set snapshot=?,sha256=?',(b,sha(b.encode())))
 actors={i:N(personal_name=n,common_name='human',creature_type='human') for i,n in c.execute('select id,name from actors where id in (142,645)')};loc=dict(c.execute('select id,current_location_id from actors where id in (142,645)'));assert loc[142]==loc[645];sim=N(ecs=N(get=lambda k:{CreatureIdentity:actors}.get(k,{})),tick=tick,seed=1947);account=build_witness_subject_account(sim,142,645);assert account['suspect_eid'] is None
 mem=cp['investigation'];old=json.loads(json.dumps(mem.get('645')));key=f'unknown:142:{tick}';name=c.execute('select name from locations where id=?',(loc[142],)).fetchone()[0];note_perception(mem,key,'Unidentified person',str(loc[142]),name,'unknown',json.dumps(account['description'],sort_keys=True),tick,day);assert mem.get('645')==old
 result=dict(day=day,tick=tick,account=account,anonymous_key=key,identity_verified=False,needs_before=before,needs_after=ch['needs'],awake_assumption=True);cp['investigation_followup']=result;c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));c.execute('insert into integration_receipts values(?,?,?)',(f'followup:142:{tick}',day,'witness'));assert all(sha(json.dumps(s[k],sort_keys=True).encode())==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit()
result['restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_investigate_action/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
