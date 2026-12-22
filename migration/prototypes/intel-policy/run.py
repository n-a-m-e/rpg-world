import sqlite3,json,hashlib,subprocess,sys,glob
from pathlib import Path
p=Path(__file__).parent;r=p.parent;f=p/'world.db'
f.unlink(missing_ok=True)
with sqlite3.connect(r/'unified_scheduler/world.db') as a,sqlite3.connect(f) as b:a.backup(b)
sys.path[:0]=[str(r/'retest/src/Caerness-master'),glob.glob(str(r/'injury_mystery/src/emergent*/src'))[0]]
from engine import simulation,belief
from emergent_rpg.world.demo import build_demo_world
from emergent_rpg.domain.models import Fact,FactInferenceRule
from emergent_rpg.engine.mystery import MysteryGraph
with sqlite3.connect(f) as c:
 c.row_factory=sqlite3.Row;c.execute('begin immediate');day,tick=c.execute('select day,tick from integration_clock').fetchone();s=json.loads(c.execute('select payload from integration_checkpoint').fetchone()[0]);old=s['day306_projection']['followup_inference'];at,raw,h=c.execute('select tick,snapshot,sha256 from integration_aeon').fetchone();assert at==tick and hashlib.sha256(raw.encode()).hexdigest()==h;m=json.loads(raw)['missions']['1'];assert not m['is_active'] and m['rewards']['intel_gathered'] and m['target_entity_id'] is None;assert str(old['claim']) in m['description'];assert not old['identity_verified'];assert day==simulation.current_day(c)
 world=build_demo_world();facts={'report':'Anonymous testimony','mission':'Intelligence mission completed','unknown':'Identity unverified','review':'Further identity evidence required','identified':'Identity verified','sanction':'Sanction eligible'};world.facts={k:Fact(id=k,proposition=v,source='campaign') for k,v in facts.items()};world.inference_rules={'review':FactInferenceRule(id='review',premises={'report','mission','unknown'},conclusion='review'),'sanction':FactInferenceRule(id='sanction',premises={'identified'},conclusion='sanction')};world.player_known_facts={'report','mission','unknown'};inferred=[e.fact_id for e in MysteryGraph.infer_events(world,world.player_id,tick)];assert inferred==['review'];ids=[142,645,140];votes=['no','no','yes'];vote=json.loads(subprocess.check_output([sys.executable,str(r/'unified_politics/worker.py'),'vote',*map(str,ids),*votes]));assert vote!='adopted'
 result=dict(day=day,tick=tick,mission=1,claim=old['claim'],inferred=inferred,identity_verified=False,votes=dict(zip(map(str,ids),votes)),tally=vote,sanction_applied=False)
 c.execute('insert into integration_receipts values(?,?,?)',('mission-policy:1',day,'mission_policy'));s['current_projection']['mission_policy']=result;c.execute('update integration_checkpoint set payload=?',(json.dumps(s,sort_keys=True),));assert all(hashlib.sha256(json.dumps(s[k],sort_keys=True).encode()).hexdigest()==h for k,h in c.execute('select key,sha256 from integration_projection_registry'));assert c.execute('pragma integrity_check').fetchone()[0]=='ok';assert not c.execute('pragma foreign_key_check').fetchall();c.commit()
result['restore']=json.loads(subprocess.check_output([sys.executable,str(r/'unified_scheduler/restore.py'),str(f)]));(p/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
